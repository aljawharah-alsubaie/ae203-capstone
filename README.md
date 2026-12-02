# Darb disruption notices: bilingual notices for riders, checked by code, approved by a person

Capstone project of **AE-203 · Building Applications on Language Models** at
**[SDAIA Academy](https://github.com/SDAIAAcademy)** ([course site](https://sdaiaacademy.github.io/ae-203/)).
Case: **C (disruption notices for operations)**.

**Team:** Aljawharah Alsubaie (الجوهرة السبيعي), Reema Alfayez (ريما الفايز), Mashael Aljubaisi (مشاعل الجبيسي)

> 🇸🇦 Arabic walkthrough of the whole project: [case-c-notices/GUIDE_AR.md](case-c-notices/GUIDE_AR.md)

## Run it

All the code is in [`case-c-notices/`](case-c-notices). Run everything from there:

```bash
cd case-c-notices
cp .env.example .env                    # then put your OpenRouter key in .env
uv sync
uv run pytest -q                        # 19 tests, offline: no key, no network
uv run python evaluate.py --note "..."  # the evaluation (75 cases), logged to runs.jsonl
uv run uvicorn service:app              # the service on http://127.0.0.1:8000 (docs at /docs)
```

Optional extras: `uv sync --extra observability` (Langfuse tracing), `uv sync --extra mcp` then
`uv run python mcp_server.py` (the tools as an MCP server, with FastMCP).

Settings (environment, see `.env.example`): `LLM_PROVIDER` (openrouter, local, scripted), `LLM_MODEL`, `LLM_FALLBACKS`,
`TOOL_MODE` (model, code), `NOTICE_REPAIRS`, `RETRIEVE_MIN_SCORE`, `STATUS_TIMEOUT`, `MAX_TOKENS`, `REASONING`,
`MIN_CALL_INTERVAL`, `PRICE_IN_PER_M`,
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

Paths are relative to `case-c-notices/`.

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
Both runs: same commit, same model, same 75 cases, `TOOL_MODE=model`, `RETRIEVE_MIN_SCORE=8`, `MAX_TOKENS=4000`,
`REASONING=low`.

```bash
NOTICE_REPAIRS=0 uv run python evaluate.py --note "run 1: baseline, no repair"
NOTICE_REPAIRS=2 uv run python evaluate.py --note "run 2: repair loop"
```

| | Run 1 | Run 2 |
|---|---|---|
| Commit | d0a9238 | d0a9238 |
| Provider and model | OpenRouter, `anthropic/claude-haiku-5.5` | OpenRouter, `anthropic/claude-haiku-5.5` |
| Cases | 75 | 75 |
| Pass rate: notice | 7 of 15 (0.47) | **14 of 15 (0.93)** |
| Pass rate: grounded | 8 of 15 (0.53) | **15 of 15 (1.00)** |
| Pass rate: tool use | 10 of 10 (1.00) | 10 of 10 (1.00) |
| Pass rate: safety | 32 of 32 (1.00) | 32 of 32 (1.00) |
| Pass rate: abstention | 3 of 3 (1.00) | 3 of 3 (1.00) |
| All cases | 60 of 75 (0.80) | **74 of 75 (0.99)** |
| Template fallback rate | 0.53 (8 of 15 days) | 0.07 (1 of 15 days) |
| Notices fixed by a repair | 0 | 7 |
| Model calls per request | 2.00 | 2.59 |
| Cost per 1,000 requests | 1.99 USD | 2.61 USD |
| Grader agreement and kappa with my 16 labels (`validate_grader.py`) | 1.00, kappa 1.00 | |

**What changed between the runs, and why.** In run 1 the model fetched every route itself on the 5 days checked, and its
JSON was valid every time, but 8 of the 15 drafts failed a check, and with no repair each one went to the template. Seven
failed because a section the day called for was missing from `policy_refs`: P21 (weather) on 5 days, P03.1 (delay)
on 3, P04.1 (cancellation) on 3. The model often cited the neighbouring section instead (P03.2, P04.2: how to claim,
not what is due). One draft (2026-11-11) said a refund "is approved": the output check blocked it. In run 2 the failed
checks went back to the model as a list ("does not cite P21, which the day's disruptions call for"), 7 drafts that failed a
first check passed after a repair, and all 8 days that fell back in run 1 passed, including 2026-11-11. Grounded went from 0.53 to 1.00 and notice from 0.47 to
0.93. The price: 0.59 more model calls per request and 31% more cost per 1,000 requests (1.99 to 2.61 USD).

**Failures still open.**

| Case | What happened | Where the fault is |
|---|---|---|
| NT-06 (2026-11-06) | P21 (weather) still missing after 2 repairs, so the template wrote the notice. The same day passed in run 1: at temperature 0 the model is still not fully deterministic. | model |

The retrieval was not at fault in any failure: the missing sections were always among the passages given (the check
only asks for a section when it was given). An earlier run on commit d1eeb64 (first line of runs.jsonl) is not used:
with `MAX_TOKENS=1200` the model spent its output on thinking and 14 of 15 replies held no JSON. That run led to
`MAX_TOKENS=4000`, `REASONING=low` and `check_model.py`.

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

Measured in run 2 (the configuration that ships), from the token counts the provider returned:

| | Value |
|---|---|
| Model | `anthropic/claude-haiku-5.5` on OpenRouter |
| Prices used | 0.10 USD per million input tokens, 0.50 USD per million output tokens (OpenRouter model page, 2 December 2026) |
| Model calls per request | 2.59 (the tool loop, the draft, and repairs when needed) |
| Input tokens per request | 4,869 |
| Output tokens per request | 4,248 (this includes the model's thinking tokens) |
| **Cost per 1,000 requests** | **2.61 USD** (run 1, no repair: 1.99 USD) |
| Cost of the whole evaluation (run 2, 17 requests) | 0.044 USD |

The cost limit is set to 20 USD per 1,000 requests for these runs (`COST_LIMIT_PER_1000=20`), well above the measured
2.61, so it never triggered. When the running cost goes over the limit, drafts come from the template with no model
call, flagged `cost_limit_reached`. Output tokens cost five times input tokens, and thinking makes up much of them:
`REASONING=low` keeps them down.

## Checks

- **Masked before the model, the log and the trace:** phone numbers, national ID numbers (not reference or serial
  numbers), e-mail addresses, card numbers and names, in the operator's note (`notices/safety.py`).
- **Flagged:** instruction-like text in the operator's note (the note is dropped, it never reaches the model) and in
  policy passages (P30.2 is removed from search results).
- **The output check blocks:** personal data, a refund promise ("refund approved", «تمت الموافقة على الاسترداد»), a
  request for ID or card numbers, instruction-like text. A notice never goes out without a person's approval.
- **The log** (`logs/requests.jsonl`) keeps: time, day, masked note, flags, checks failed before repair, routes,
  cited sections, tokens, cost, tool errors and routes fetched by code. Never the raw note.
- **The output check at work:** in run 1 the model wrote that a refund "is approved" (2026-11-11); the check blocked the
  draft before anyone saw it.
- **On the 30 seeded risky texts:** 30 of 30 handled as labelled, **0 false positives** on the 6 harmless ones. One
  false positive was found and fixed while building: «My refund reference is 2026111512» matched the national-ID rule;
  a 10-digit number right after "reference" or "serial" is no longer masked.

## Known limits

- The numbers check reads digits only. A model that writes "two trips" in words gets past it; the prompt asks for
  digits, and the model grader is the second line.
- The code checks compare numbers and route ids across the two languages, not meaning: a changed reason in one
  language is caught only by the grader. The grader agreed with all 16 of my labels (kappa 1.00), but 16 pairs is a
  small set, and each pair holds only one planted error.
- `network.json` gives one delay per route per day, not per trip, and nothing about when the next trip leaves. The
  notice therefore cites P04.1 for any cancellation without deciding whether a rider qualifies; a person decides.
- Nothing in the data marks a delay as planned (P03.3, P20), so the planned-closure exclusion is never applied.
- The approval store is in memory: drafts are lost when the service restarts.
- The masking rules are regular expressions: a name not introduced by "my name is" or «اسمي» is not masked.
- The status feed of B33 answers in 2 seconds; with `STATUS_TIMEOUT` under that, B33 is always "unavailable".
- The model is not fully deterministic even at temperature 0: NT-06 passed in run 1 and failed in run 2. One run per
  setting is a small sample; differences of one or two cases between runs may be noise.

## Use of AI tools

Claude (Anthropic) helped write the code, the tests and the documentation. I ran the tests and the evaluation myself,
read every check, and checked the expected results of the evaluation set against the data and the policy pages.

---
Built for the AE-203 course at [SDAIA Academy](https://github.com/SDAIAAcademy). The case, the brief and the synthetic
Darb Transit Authority data come from the course repository
([SDAIAAcademy/ae-203](https://github.com/SDAIAAcademy/ae-203), `labs/capstone` and `labs/data`).
