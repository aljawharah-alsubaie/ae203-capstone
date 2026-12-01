"""The notice assistant as a web service.

    uv run uvicorn service:app            # http://127.0.0.1:8000, docs at http://127.0.0.1:8000/docs

GET  /health                    the service is up; which provider and model it uses (no model call)
POST /ask                       an operator's request in words ("Draft the notice for 3 November") -> a draft
POST /notices                   the same with a date field -> a draft, waiting for approval
GET  /notices/{id}              a draft and its status
POST /notices/{id}/approve      a person approves the draft (only then may it go out)
POST /notices/{id}/reject       a person rejects it, with a reason
"""
from __future__ import annotations

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from notices import data as D
from notices.assistant import NoticeAssistant
from notices.config import Settings
from notices.schemas import Notice


class AskRequest(BaseModel):
    text: str = Field(min_length=1, max_length=2000, description="The operator's request, English or Arabic")
    note: str | None = Field(default=None, max_length=2000, description="Optional context from the operator")


class NoticeRequest(BaseModel):
    date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$", description="Service day, YYYY-MM-DD")
    note: str | None = Field(default=None, max_length=2000)


class AskReply(BaseModel):
    answered: bool
    message: str
    notice: Notice | None = None


class Approval(BaseModel):
    approver: str = Field(min_length=2, max_length=100)


class Rejection(Approval):
    reason: str = Field(min_length=3, max_length=500)


def make_app(settings: Settings | None = None, assistant: NoticeAssistant | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    bot = assistant or NoticeAssistant(settings)
    app = FastAPI(title="Darb disruption notices", version="1.0")
    first, last = D.service_window()

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok", "provider": settings.provider, "model": settings.model,
                "tool_mode": settings.tool_mode, "service_window": [first, last]}

    @app.post("/ask", response_model=AskReply)
    def ask(req: AskRequest) -> AskReply:
        return AskReply(**bot.ask(req.text, req.note))

    @app.post("/notices", response_model=Notice)
    def create(req: NoticeRequest) -> Notice:
        try:
            return bot.draft(req.date, req.note)
        except ValueError as e:
            raise HTTPException(422, str(e)) from None

    @app.get("/notices/{notice_id}", response_model=Notice)
    def get(notice_id: str) -> Notice:
        if notice_id not in bot.store:
            raise HTTPException(404, f"no notice {notice_id}")
        return bot.store[notice_id]

    @app.post("/notices/{notice_id}/approve", response_model=Notice)
    def approve(notice_id: str, body: Approval) -> Notice:
        return _decide(lambda: bot.approve(notice_id, body.approver), notice_id)

    @app.post("/notices/{notice_id}/reject", response_model=Notice)
    def reject(notice_id: str, body: Rejection) -> Notice:
        return _decide(lambda: bot.reject(notice_id, body.approver, body.reason), notice_id)

    return app


def _decide(action, notice_id: str) -> Notice:
    try:
        return action()
    except KeyError:
        raise HTTPException(404, f"no notice {notice_id}") from None
    except ValueError as e:
        raise HTTPException(409, str(e)) from None


app = make_app()
