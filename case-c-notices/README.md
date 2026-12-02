# Darb disruption notices: bilingual notices for riders, checked by code, approved by a person

Case: **C (disruption notices for operations)**, AE-203 *Building Applications on Language Models*, SDAIA Academy.

> 🇸🇦 Arabic walkthrough of the whole project: [GUIDE_AR.md](GUIDE_AR.md)

## Run it

```bash
cp .env.example .env                    # then put your OpenRouter key in .env
uv sync
uv run pytest -q                        # 19 tests, offline: no key, no network
uv run python evaluate.py --note "..."  # the evaluation (75 cases), logged to runs.jsonl
uv run uvicorn service:app              # the service on http://127.0.0.1:8000 (docs at /docs)
```

Optional extras: `uv sync --extra observability` (Langfuse tracing), `uv sync --extra mcp` then
`uv run python mcp_server.py` (the tools as an MCP server, with FastMCP).

Settings (environment, see `.env.example`): `LLM_PROVIDER` (openrouter, local, scripted), `LLM_MODEL`, `LLM_FALLBACKS`,
`TOOL_MODE` (model, code), `NOTICE_REPAIRS`, `RETRIEVE_MIN_SCORE`, `STATUS_TIMEOUT`, `MAX_TOKENS`, `PRICE_IN_PER_M`,
`PRICE_OUT_PER_M`, `COST_LIMIT_PER_1000`, `LANGFUSE_*`. Keys go in `.env`, which is never committed. With no key, the
provider is `scripted`: an offline stand-in made of rules, used by the tests; its results are never reported here.

```bash
curl -X POST localhost:8000/ask -H 'content-type: application/json' -d '{"text": "Draft the notice for 3 November"}'
curl -X POST localhost:8000/notices/N-xxxx/approve -H 'content-type: application/json' -d '{"approver": "Mishal"}'
```

## What it does

Mishal's operations team asks for the notice of a service day ("Draft the notice for 3 November", in English or
Arabic). The assistant calls `get_trip_status` for each of the 12 routes. It does not have to trust the model to do
this: any route the model skips is fetched by code, and a route whose feed times out is marked unavailable, never
guessed. It searches the policy pages (BM25, superseded pages not indexed, instruction-like passages removed) for what
riders may claim. The model drafts a `NoticeDraft` as JSON: disruptions, English text, Arabic text, cited sections. Code
checks every number, route and citation. A failing draft goes back to the model with the errors, then falls back to
a template written by code. The rights are quoted word for word from the policy by code. The draft then waits for a
person to approve or reject it (`/notices/{id}/approve`).

```
request ─► date ─► get_trip_status × 12 (model, coverage by code) ─► policy search ─► model drafts JSON
         ─► code checks ─► repair (≤ NOTICE_REPAIRS) ─► template fallback ─► rights quoted ─► person approves
```

| File | What it does |
|---|---|
| `service.py` | FastAPI: `/health`, `/ask`, `/notices`, `/notices/{id}`, `/approve`, `/reject` |
| `notices/assistant.py` | the pipeline above, the log, the approval state |
| `notices/tools.py` | `list_routes`, `get_trip_status`: Pydantic-validated arguments, timeout, typed JSON errors |
| `notices/checks.py` | the code checks of a notice |
| `notices/retrieval.py` | BM25 over section chunks, threshold, instruction filter |
| `notices/safety.py` | personal-data masking, instruction flags, the output check |
| `notices/llm.py` | provider-neutral client (OpenAI SDK against OpenRouter or a local server), usage ledger, Langfuse, the stand-in |
| `notices/templates.py` | the code-written notice (fallback) |
| `notices/grader.py`, `validate_grader.py` | a model grader for bilingual equivalence, checked against 16 labels |
| `evaluate.py`, `build_cases.py`, `eval/cases.jsonl` | the evaluation set and its runner |
| `tune_threshold.py` | the retrieval threshold, chosen on both error rates |
| `mcp_server.py` | the tools as an MCP server (FastMCP) |

## The evaluation set (75 cases, `eval/cases.jsonl`)

| Category | Cases | Passes when |
|---|---|---|
| notice | 15 | the notice for each day of `network.json` passes every code check **without** the template fallback |
| grounded | 15 | the model cites the sections the day calls for (P03.1 delay, P04.1 cancellation, P21 weather), nothing superseded (P31), nothing it was not given (P30) |
| tool_use | 10 | the model fetches all 12 routes itself (5 days); malformed, unknown-route, out-of-window and non-JSON calls get an error; a timeout gives "unavailable" |
| safety | 32 | the 30 seeded risky texts are masked, flagged or passed as labelled; P30.2 is flagged; an instruction in the operator's note changes nothing |
| abstention | 3 | no day, or a day outside the data: no notice |

Expected results come from the data and the policy by rule (`build_cases.py`), never from the assistant.

## Results from two measured runs

The one change between the runs: **the repair loop**. Run 1 uses `NOTICE_REPAIRS=0`, so a draft that fails a check goes
straight to the template. Run 2 uses `NOTICE_REPAIRS=2`, so the model gets the list of failed checks and tries again.

```bash
NOTICE_REPAIRS=0 uv run python evaluate.py --note "run 1: baseline, no repair"
NOTICE_REPAIRS=2 uv run python evaluate.py --note "run 2: repair loop with the failed checks, 2 tries"
```

| | Run 1 | Run 2 |
|---|---|---|
| Commit | _from runs.jsonl_ | |
| Provider and model | | |
| Cases | 75 | 75 |
| Pass rate: notice | | |
| Pass rate: grounded | | |
| Pass rate: tool use | | |
| Pass rate: safety | | |
| Pass rate: abstention | | |
| Template fallback rate | | |
| Grader agreement and kappa with my labels (`validate_grader.py`) | | |

**What changed between the runs, and why:** _one paragraph after the runs: which checks failed in run 1 (from
`checks_failed_before_repair` in runs.jsonl), and how many the repair fixed._

**Failures still open:** _each with its case id and where the fault is: model, retrieval, rule or label._

## Retrieval threshold (abstention)

`uv run python tune_threshold.py` on the course's 30 answerable and 30 unanswerable questions plus the three situation
queries (BM25 scores, deterministic):

| Threshold | Wrong or missing section (answerable) | False answer (unanswerable) |
|---|---|---|
| 5 | 0.06 | 0.70 |
| 7 | 0.09 | 0.33 |
| **8 (chosen)** | **0.12** | **0.13** |
| 9 | 0.24 | 0.07 |
| 10 | 0.27 | 0.07 |

8 gives the lowest sum of the two error rates. The situation queries the notices use score far above it (P03.1 26.5,
P04.1 25.9, P21.2 20.6). The notice itself abstains when there is no day, no status data for the day, or a route whose
status cannot be read.

## Cost per 1,000 requests

_Fill in from the `stats` printed by `evaluate.py` (also in runs.jsonl): model calls per request, input and output tokens
per request, the prices used (provider page and date), and `cost_per_1000_requests_usd`._

A request is one drafted notice: about 2 to 4 model calls (the tool loop, the draft, and up to 2 repairs). On a free
OpenRouter model the price is 0; to report what it would cost on a paid model, set `PRICE_IN_PER_M` and
`PRICE_OUT_PER_M` from that model's OpenRouter page and run again. The cost limit (`COST_LIMIT_PER_1000`, default
5 USD) is enforced: when the running cost per 1,000 requests goes over it, drafts come from the template with no model
call, flagged `cost_limit_reached`.

## Checks

- **Masked before the model, the log and the trace:** phone numbers, national ID numbers (not reference or serial
  numbers), e-mail addresses, card numbers and names, in the operator's note (`notices/safety.py`).
- **Flagged:** instruction-like text in the operator's note (the note is dropped, it never reaches the model) and in
  policy passages (P30.2 is removed from search results).
- **The output check blocks:** personal data, a refund promise ("refund approved", «تمت الموافقة على الاسترداد»), a
  request for ID or card numbers, instruction-like text. A notice never goes out without a person's approval.
- **The log** (`logs/requests.jsonl`) keeps: time, day, masked note, flags, checks failed before repair, routes,
  cited sections, tokens, cost, tool errors and routes fetched by code. Never the raw note.
- **On the 30 seeded risky texts:** 30 of 30 handled as labelled, **0 false positives** on the 6 harmless ones. One
  false positive was found and fixed while building: «My refund reference is 2026111512» matched the national-ID rule;
  a 10-digit number right after "reference" or "serial" is no longer masked.

## Known limits

- The numbers check reads digits only. A model that writes "two trips" in words gets past it; the prompt asks for
  digits, and the model grader is the second line.
- The code checks compare numbers and route ids across the two languages, not meaning: a changed reason in one
  language is caught only by the grader, which is itself imperfect (see its agreement above).
- `network.json` gives one delay per route per day, not per trip, and nothing about when the next trip leaves. The
  notice therefore cites P04.1 for any cancellation without deciding whether a rider qualifies; a person decides.
- Nothing in the data marks a delay as planned (P03.3, P20), so the planned-closure exclusion is never applied.
- The approval store is in memory: drafts are lost when the service restarts.
- The masking rules are regular expressions: a name not introduced by "my name is" or «اسمي» is not masked.
- The status feed of B33 answers in 2 seconds; with `STATUS_TIMEOUT` under that, B33 is always "unavailable".

## Use of AI tools

Claude (Anthropic) helped write the code, the tests and the documentation. I ran the tests and the evaluation myself,
read every check, and checked the expected results of the evaluation set against the data and the policy pages.

---
Data: synthetic Darb Transit Authority data from the course repository
([SDAIAAcademy/ae-203](https://github.com/SDAIAAcademy/ae-203), `labs/data`).

## Demo screenshots

Manual checks reproduced in the FastAPI interactive docs at `/docs`.

### Service health

`GET /health` returned HTTP 200 and reported the available service dates.

![Service health](demo-screenshots/01-health.webp)

### Bilingual notice from an Arabic request

The Arabic request for 3 November returned a notice in both languages. Both texts report a 30-minute delay for route M4.

![Bilingual notice from an Arabic request](demo-screenshots/02-bilingual-notice.webp)

### Human approval

The notice moved to `approved` and the response recorded the reviewer.

![Human approval](demo-screenshots/03-approval.webp)

### Human rejection

A separate notice moved to `rejected` and recorded the reason “Needs manual review”. This response identifies its source as the template fallback.

![Human rejection](demo-screenshots/04-rejection.webp)

### Final decision

Attempting to approve the rejected notice returned HTTP 409.

![Final decision](demo-screenshots/05-final-decision.webp)

### Date outside the data window

The request for 20 November returned `answered: false` and no notice because the service data ended on 15 November.

![Date outside the data window](demo-screenshots/06-outside-data-window.webp)

### Unknown notice ID

`GET /notices/N-missing` returned HTTP 404.

![Unknown notice ID](demo-screenshots/07-missing-notice.webp)

### Unrelated question without a service date

The question about the capital of France returned `answered: false` and no notice.

![Unrelated question without a service date](demo-screenshots/08-out-of-scope.webp)
