# Career Compass

AI-powered career guidance API. Given a user profile (or a PDF resume),
Career Compass produces ranked career recommendations, a skill-gap analysis,
a week-by-week learning roadmap, mock-interview feedback, tailored portfolio
project ideas, and structured resume review — backed by Google Gemini or a
local Ollama model.

Built on FastAPI + Pydantic, with a swappable AI provider behind a
`BaseAIClient` abstraction (and an optional fallback chain) so the same
service code runs against either backend.

The original assignment brief is preserved in
[docs/PROBLEM_STATEMENT.md](docs/PROBLEM_STATEMENT.md). Architecture deep
dives live alongside it:

- [docs/CLASS_DIAGRAM.md](docs/CLASS_DIAGRAM.md)
- [docs/COMPONENT_DIAGRAM.md](docs/COMPONENT_DIAGRAM.md)
- [docs/SEQUENCE_DIAGRAM.md](docs/SEQUENCE_DIAGRAM.md)
- [docs/DATAFLOW_DIAGRAM.md](docs/DATAFLOW_DIAGRAM.md)

---

## Status

**Shipped**

- ✅ Career recommendations (`POST /career/recommend`)
- ✅ Skill gap analysis (`POST /skill-gap/`)
- ✅ Learning roadmap (`POST /roadmap/`)
- ✅ Roadmap **streaming via Server-Sent Events** (`POST /roadmap/stream`)
- ✅ Mock interview feedback (`POST /interview/`)
- ✅ Portfolio project ideas (`POST /portfolio/`)
- ✅ Resume analysis from PDF upload (`POST /resume/analyze`)
- ✅ Pluggable Gemini / Ollama provider with **fallback chain** + tenacity retries
- ✅ Optional **HTML report write** to `reports/` for `/roadmap/` and `/portfolio/` via `?save_html=true`
- ✅ Optional **LLM model + token usage** on every response via `?include_meta=true`
- ✅ Two-tier input validation: Pydantic (HTTP 422) + LLM-side semantic check (HTTP 400)
- ✅ Unit + integration test suites (370+ tests, 99% coverage)
- ✅ pylint 10.00/10

**On the plan**

- 🚧 Persistent user profiles + history
- 🚧 Feedback loop that refines future recommendations
- 🚧 Frontend prototype
- 🚧 Provider-side JSON mode (Gemini `response_mime_type` / Ollama `format=json`) for tighter response shape guarantees

---

## Quick start

### Prerequisites

- Python 3.10+
- One of:
  - A Google Gemini API key, **or**
  - A running [Ollama](https://ollama.com/) instance with a chat model pulled
    (default: `gemma2:2b` — note that very small models may struggle with
    the LLM-side validation step; `llama3.1:8b` or larger is more reliable)

### Install

```bash
git clone https://github.com/PeriyasamyKK/Carrer_compass_Ai.git
cd Carrer_compass_Ai

python -m venv .venv
source .venv/bin/activate     # Windows: .venv\Scripts\activate

pip install -r dependencies.txt
```

### Configure

Create a `.env` file in the repo root:

```env
# Primary provider
AI_PROVIDER=gemini             # or "ollama"

# Optional fallback: if the primary errors, the next client takes over
AI_FALLBACK_PROVIDER=ollama    # omit for no fallback

# If using Gemini
GEMINI_API_KEY=your_key_here
GEMINI_MODEL=gemini-flash-latest

# If using Ollama (defaults shown)
OLLAMA_MODEL=gemma2:2b
OLLAMA_BASE_URL=http://localhost:11434

# App
APP_ENV=development
APP_HOST=0.0.0.0
APP_PORT=8000
DEBUG=true
```

See [Configuration](#configuration) below for the full env-var table.

### Run

```bash
uvicorn app.main:app --reload
```

Then open <http://localhost:8000/docs> for interactive Swagger docs, or
<http://localhost:8000/health> for a health check.

### Try it

```bash
# Skill gap analysis (JSON)
curl -X POST http://localhost:8000/skill-gap/ \
  -H 'Content-Type: application/json' \
  -d '{
    "current_skills": ["Python", "SQL"],
    "target_role": "Data Engineer",
    "experience_level": "mid"
  }'

# Roadmap with HTML report saved to disk + token usage in JSON
curl -X POST 'http://localhost:8000/roadmap/?save_html=true&include_meta=true' \
  -H 'Content-Type: application/json' \
  -d '{
    "skill_gaps": ["PyTorch", "Statistics"],
    "target_role": "ML Engineer",
    "timeline_weeks": 6
  }'

# Streaming roadmap as Server-Sent Events
curl -N -X POST http://localhost:8000/roadmap/stream \
  -H 'Content-Type: application/json' \
  -d '{
    "skill_gaps": ["PyTorch", "Statistics"],
    "target_role": "ML Engineer",
    "timeline_weeks": 6
  }'

# Resume analysis from PDF
curl -X POST http://localhost:8000/resume/analyze \
  -F 'file=@resume.pdf'
```

A small browser demo for the streaming endpoint is at
[docs/stream_demo.html](docs/stream_demo.html) — open it in any browser
(while the server is running) to watch tokens arrive incrementally.

---

## API

Full schema is at `/docs` once the server is running. Summary:

| Method | Path                  | Description                              | Notes |
|--------|-----------------------|------------------------------------------|-------|
| POST   | `/career/recommend`   | Ranked career-path recommendations       | API-key gated |
| POST   | `/skill-gap/`         | Gap analysis vs a target role            | |
| POST   | `/roadmap/`           | Weekly learning roadmap                  | `?save_html=true` writes a styled HTML page to `reports/` |
| POST   | `/roadmap/stream`     | Same as `/roadmap/` but Server-Sent Events | `event: token` per LLM chunk, then `event: result` |
| POST   | `/interview/`         | Score a mock-interview answer            | |
| POST   | `/portfolio/`         | Portfolio project ideas                  | `?save_html=true` writes a styled HTML page to `reports/` |
| POST   | `/resume/analyze`     | Structured AI feedback on a PDF resume   | multipart upload, 5 MB cap |
| GET    | `/health`             | Health probe                             | |
| GET    | `/`                   | Welcome / link to docs                   | |

**Shared query parameters** (where applicable):

- `?include_meta=true` — appends `llm_meta` (model + prompt/completion/total tokens) to the response.
- `?save_html=true` (roadmap + portfolio only) — also writes a self-contained HTML report under `reports/`; the absolute path comes back as `html_report_path` on the JSON response.

> The API-key gate on `/career/recommend` currently re-uses `GEMINI_API_KEY`
> as the request key — see [Known limitations](#known-limitations).

---

## Input validation

Every request is validated in two layers:

1. **Pydantic field + cross-field validators** (HTTP 422).
   Strip whitespace, reject empty / whitespace-only / over-length items,
   require alphabetic characters in identifier strings, catch cross-field
   contradictions (e.g. `target_role` already appearing in `current_skills`,
   `experience_level: "senior"` with `years_experience: 0`).

2. **LLM-side semantic check** (HTTP 400).
   Every prompt includes a `VALIDATION` block instructing the LLM to return
   `{"validation_error": "<one-sentence explanation>"}` if the inputs don't
   make sense as a coherent task (gibberish skills, fake roles, refusals
   instead of answers, PDFs that aren't resumes). The service calls
   `raise_if_validation_error(data)` immediately after `call_ai_and_parse`,
   turning the LLM-flagged error into a `ValueError` that the API layer
   converts to a 400 with the LLM's user-facing message.

| Failure shape | HTTP status |
|---|---|
| `current_skills: ["Python", "   "]` (whitespace) | 422 |
| `target_role: "!!!"` (punctuation-only) | 422 |
| `experience_level: "senior"` + `years_experience: 0` | 422 |
| `current_skills: ["String", "Boolean"]` (primitive types, not skills) | 400 (LLM-flagged) |
| `target_role: "I want to be rich"` (not a job title) | 400 (LLM-flagged) |
| PDF that's actually a novel chapter | 400 (LLM-flagged) |

---

## Configuration

| Variable                | Default                        | Purpose                                                       |
|-------------------------|--------------------------------|---------------------------------------------------------------|
| `AI_PROVIDER`           | `ollama`                       | `gemini` or `ollama` — primary backend                        |
| `AI_FALLBACK_PROVIDER`  | _(unset)_                      | Optional secondary; when set, wraps primary in `FallbackAIClient` |
| `GEMINI_API_KEY`        | _(unset)_                      | Required when `AI_PROVIDER=gemini` (or used as fallback)      |
| `GEMINI_MODEL`          | `gemini-flash-latest`          | Gemini model name                                             |
| `GEMINI_URL`            | _(unset)_                      | Legacy; retained for backward compatibility, not in use today |
| `OLLAMA_MODEL`          | `gemma2:2b`                    | Ollama model name (must be pulled locally)                    |
| `OLLAMA_BASE_URL`       | `http://localhost:11434`       | Ollama server URL                                             |
| `APP_ENV`               | `development`                  | `development` or `production` (toggles CORS allowlist)        |
| `APP_HOST`              | `0.0.0.0`                      | Uvicorn bind host                                             |
| `APP_PORT`              | `8000`                         | Uvicorn bind port                                             |
| `DEBUG`                 | `false`                        | Enable verbose error responses + uvicorn reload               |
| `DATABASE_URL`          | _(unset)_                      | Reserved for future persistence work; currently unused        |

---

## Architecture

```
HTTP request / multipart PDF
            │
            ▼
┌────────────────────────────────────┐
│ app/api/*.py                       │   FastAPI routers — thin request/response,
│   career, skill_gap, roadmap,      │   accept ?include_meta / ?save_html
│   interview, portfolio, resume     │
└─────────────────┬──────────────────┘
                  │
                  ▼
┌────────────────────────────────────┐
│ app/schemas/*.py                   │   Pydantic field + cross-field validators
│   (HTTP 422 for structural issues) │
└─────────────────┬──────────────────┘
                  │
                  ▼
┌────────────────────────────────────┐
│ app/services/*.py                  │   Build prompt → call_ai_and_parse →
│   one service per feature          │   raise_if_validation_error (HTTP 400) →
│                                    │   enrich → optional HTML report write
└─────┬──────────────────────┬───────┘
      │                      │
      ▼                      ▼
┌──────────────┐     ┌────────────────────────────────┐
│ app/utils/   │     │ app/ai/base.py                 │   BaseAIClient (abstract)
│  prompt_utils│     │   GeminiClient                 │   complete() + stream(),
│  llm_call    │     │   OllamaClient                 │   tenacity retries
│  parse_utils │     │   FallbackAIClient             │
│  skill_utils │     │   AIResponse / StreamChunk     │
│  roadmap_utils│    └────────────────────────────────┘
│  pdf_utils   │
│  schema_validators
│  html_utils,
│  roadmap_html, portfolio_html
│  report_writer
└──────────────┘
```

**Key design decisions**

- **Schemas-first.** Every endpoint has Pydantic request + response models in
  `app/schemas/` with field validators + cross-field model validators. The
  contract is enforceable before any token is spent.
- **AI provider abstraction.** Services depend only on `BaseAIClient`. The
  default factory wires up `GeminiClient`, `OllamaClient`, or a
  `FallbackAIClient` chain based on env-vars. Each concrete client wraps its
  network call with tenacity-backed retries on transient errors.
- **Streaming first-class.** `BaseAIClient.stream()` is part of the abstract
  interface; `RoadmapService.generate_stream()` yields token events and
  finishes with a post-processed `result` event built from the same pipeline
  as the non-streaming path. `FallbackAIClient` only falls back if the
  primary errors *before* any chunk is yielded — once a partial output has
  been observed, mid-stream failures are re-raised.
- **Two-tier validation.** Pydantic catches structural garbage cheaply;
  the LLM catches semantic problems via the `validation_error` contract.
  Same shape for all six services — see
  [`app/utils/llm_call.py::raise_if_validation_error`](app/utils/llm_call.py).
- **Defensive parsing.** Services assume the LLM may return non-list
  payloads, non-dict items, or invalid enum values. Bad shapes are dropped
  (with a `WARNING` in `logs/app.log`), never crashed on.
- **Deterministic enrichment.** Skill match scores and gaps are computed in
  [`app/utils/skill_utils.py`](app/utils/skill_utils.py) so the numbers are
  reproducible regardless of LLM variance.
- **HTML reports are opt-in.** `?save_html=true` triggers a styled, self-
  contained HTML write to `reports/` (gitignored). Disk write failures are
  caught + logged and never fail the API call — JSON is the contract.

---

## Project structure

```
.
├── app/
│   ├── ai/base.py              # BaseAIClient + GeminiClient + OllamaClient + FallbackAIClient
│   │                           # AIResponse + StreamChunk + tenacity retry policy
│   ├── api/                    # FastAPI routers (one per feature)
│   │   ├── career.py
│   │   ├── skill_gap.py
│   │   ├── roadmap.py          # POST / and POST /stream
│   │   ├── interview.py
│   │   ├── portfolio.py
│   │   └── resume.py
│   ├── schemas/                # Pydantic request/response models + validators
│   │   ├── common.py           # LLMMeta
│   │   ├── career.py / skill_gap.py / roadmap.py / interview.py
│   │   ├── portfolio.py / resume.py
│   ├── services/               # Per-feature business logic
│   ├── utils/                  # Prompt builders, parsers, skill math, PDF, HTML,
│   │                           # report writer, schema validators, llm_call, logger
│   ├── config.py               # Env-var loader
│   ├── dependencies.py         # FastAPI DI hook (get_ai_dependency)
│   └── main.py                 # FastAPI app + 6 routers + exception handlers
├── tests/
│   ├── conftest.py             # client + fake_ai + WrappingAIMock + WrappingCallMock fixtures
│   ├── test_*.py               # Unit tests (mocked AI client)
│   ├── integration/            # In-process TestClient + FakeAIClient
│   └── contract/               # Opt-in tests that hit the real provider
├── docs/
│   ├── PROBLEM_STATEMENT.md    # Original assignment brief
│   ├── CLASS_DIAGRAM.md
│   ├── COMPONENT_DIAGRAM.md
│   ├── SEQUENCE_DIAGRAM.md
│   ├── DATAFLOW_DIAGRAM.md
│   └── stream_demo.html        # Tiny browser page for /roadmap/stream
├── reports/                    # Generated HTML reports (gitignored)
├── logs/                       # Rotating log files (gitignored)
├── dependencies.txt
├── pyproject.toml
└── README.md
```

---

## Testing

The suite is layered with pytest markers:

```bash
# Unit + integration (default; excludes contract tests)
pytest

# Unit only — fast, no I/O
pytest -m unit

# Integration only — in-process TestClient with a FakeAIClient
pytest -m integration

# Contract — hits the real Gemini / Ollama provider, opt-in
pytest -m contract

# With coverage
pytest --cov=app --cov-report=html
open htmlcov/index.html
```

Linting:

```bash
pylint app tests
```

**Current state**: 370+ tests, 99% coverage, pylint 10.00/10.

---

## Known limitations

- **API-key auth on `/career/recommend`** currently re-uses `GEMINI_API_KEY`
  as the request key ([app/main.py](app/main.py)). A dedicated app key is
  on the cleanup list.
- **LLM-side validation is probabilistic.** Small local models
  (e.g. `gemma2:2b`) sometimes skip the `VALIDATION` block and proceed to
  the analysis on inputs that should fail. A larger Ollama model
  (`llama3.1:8b` or above) or Gemini handles this much more reliably.
- **No persistence.** Profiles, recommendations, and feedback are not
  stored; `DATABASE_URL` is reserved for that future work.
- **Reports directory is local-only.** `?save_html=true` writes to the
  server's filesystem. Useful for local dev / batch jobs; remote browser
  users would need a separate mechanism (e.g. signed S3 upload).
- **Swagger UI cannot render the `/roadmap/stream` endpoint
  incrementally** — it buffers the full response before display. Use
  `curl -N` or [docs/stream_demo.html](docs/stream_demo.html) to see the
  stream behave correctly.
- **Few-shot examples in prompts are minimal.** Pylint, tests, and a
  smarter primary model carry most of the reliability burden today;
  hardening the prompts with explicit failure examples is an open improvement.

---

## Team

- Saurabh Mahadik
- Tejas Narvekar
- Periyasamy
- Pavithra

---

## License

MIT (see [pyproject.toml](pyproject.toml)).