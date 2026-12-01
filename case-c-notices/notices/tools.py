"""The tools the model may call, with validated arguments, a timeout and typed errors.

Every tool returns JSON text. An error is also JSON ({"error": ...}) that tells the model what to send instead, so a
malformed call is answered, never crashes the service.
"""
from __future__ import annotations

import concurrent.futures as cf
import json

from pydantic import BaseModel, ValidationError

from . import data as D
from .schemas import StatusArgs


class NoArgs(BaseModel):
    pass


def tool_def(name: str, description: str, model: type[BaseModel]) -> dict:
    """An OpenAI-style tool definition whose parameters come from a Pydantic model."""
    return {"type": "function", "function": {"name": name, "description": description,
                                             "parameters": model.model_json_schema()}}


TOOLS = [
    tool_def("list_routes", "List every Darb route id with its kind (metro or bus) and its name.", NoArgs),
    tool_def("get_trip_status", "Status of one route on one service day: delay in minutes, cancelled trips, reason. "
                                "Call it once for EVERY route of the day.", StatusArgs),
]


class ToolRunner:
    def __init__(self, status: D.TripStatus | None = None, timeout: float = 3.0):
        self.status = status or D.TripStatus()
        self.timeout = timeout

    def list_routes(self) -> list[dict]:
        return [{"route": r["id"], "kind": r["kind"], "name_en": r["name_en"]} for r in D.routes().values()]

    def trip_status(self, route: str, date: str) -> dict:
        """Calls the status service with a timeout. Raises TimeoutError when the feed is too slow."""
        ex = cf.ThreadPoolExecutor(1)  # not "with": leaving a with block would wait for the slow call
        fut = ex.submit(self.status.get, route, date)
        try:
            return fut.result(timeout=self.timeout)
        except cf.TimeoutError:
            raise TimeoutError(f"trip-status for {route} did not answer within {self.timeout} s") from None
        finally:
            ex.shutdown(wait=False)

    def call(self, name: str, arguments: str | dict | None) -> str:
        """Run one tool call from the model. Always returns JSON text."""
        try:
            raw = arguments if isinstance(arguments, dict) else json.loads(arguments or "{}")
        except json.JSONDecodeError as e:
            return json.dumps({"error": f"arguments are not valid JSON: {e}"})
        try:
            if name == "list_routes":
                return json.dumps(self.list_routes())
            if name == "get_trip_status":
                a = StatusArgs.model_validate(raw)
                return json.dumps(self.trip_status(a.route, a.date.isoformat()), ensure_ascii=False)
            return json.dumps({"error": f"unknown tool {name!r}; use list_routes or get_trip_status"})
        except ValidationError as e:
            return json.dumps({"error": "invalid arguments: " + "; ".join(
                f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors())})
        except D.ToolError as e:
            return json.dumps({"error": str(e)})
        except TimeoutError as e:
            return json.dumps({"error": str(e), "unavailable": True})
