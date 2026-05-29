# Career Compass — Component Diagram

High-level architecture: external actors, the FastAPI application's internal
layers (API routers → services → AI clients → utilities), shared
cross-cutting concerns, and the external AI providers.

```mermaid
flowchart TB
    %% ───────── External actors ─────────
    subgraph EXT["External actors"]
        CLIENT["HTTP client<br/>(browser / Swagger / curl)"]
        ENVFILE[(".env<br/>AI_PROVIDER, keys, URLs, AI_FALLBACK_PROVIDER")]
    end

    %% ───────── FastAPI application ─────────
    subgraph APP["Career Compass — FastAPI application"]
        direction TB

        subgraph ENTRY["Entry / app layer"]
            MAIN["main.py<br/>FastAPI app + CORS<br/>+ exception handlers<br/>+ /health, /"]
            AUTH["verify_api_key<br/>(API-key dependency on /career)"]
        end

        subgraph API["API layer (routers)"]
            CAREER_R["career.router<br/>POST /career/recommend"]
            SKILL_R["skill_gap.router<br/>POST /skill-gap/"]
            ROAD_R["roadmap.router<br/>POST /roadmap/<br/>POST /roadmap/stream"]
            INT_R["interview.router<br/>POST /interview/"]
            PORT_R["portfolio.router<br/>POST /portfolio/"]
            RES_R["resume.router<br/>POST /resume/analyze"]
        end

        subgraph SCHEMA["Schema layer (Pydantic DTOs + validators)"]
            S_CAREER["career.py<br/>Request / Suggestion / Response"]
            S_SKILL["skill_gap.py<br/>Request / Priority / Response"]
            S_ROAD["roadmap.py<br/>Request / Milestone / Response"]
            S_INT["interview.py<br/>Request / Dimension / Response"]
            S_PORT["portfolio.py<br/>Request / Project / Response"]
            S_RES["resume.py<br/>Response only (input is a file)"]
            S_COMM["common.py<br/>LLMMeta"]
        end

        subgraph SVC["Service layer (orchestration)"]
            CAREER_S["CareerRecommendService"]
            SKILL_S["SkillGapService"]
            ROAD_S["RoadmapService<br/>(generate + generate_stream)"]
            INT_S["InterviewService"]
            PORT_S["PortfolioService"]
            RES_S["ResumeAnalyzerService"]
        end

        subgraph DEP["Dependency injection"]
            DEPS["dependencies.py<br/>get_ai_dependency()"]
            FACTORY["ai/base.py<br/>get_ai_client() factory"]
        end

        subgraph AI["AI client layer"]
            BASE["BaseAIClient<br/>(abstract)<br/>complete + stream"]
            GEMINI["GeminiClient"]
            OLLAMA["OllamaClient"]
            FALL["FallbackAIClient<br/>(wraps primary + secondary)"]
            AIRESP["AIResponse / StreamChunk<br/>(text + LLMMeta)"]
        end

        subgraph UTIL["Utility layer"]
            PROMPT["prompt_utils.py<br/>build_*_prompt() — 6 prompts<br/>each with VALIDATION block"]
            LLMCALL["llm_call.py<br/>call_ai_and_parse<br/>raise_if_validation_error"]
            PARSE["parse_utils.py<br/>parse_json_response()"]
            SKILLU["skill_utils.py<br/>gap + match score"]
            ROADU["roadmap_utils.py<br/>assemble_roadmap()"]
            PDFU["pdf_utils.py<br/>extract_text_from_pdf()"]
            SVAL["schema_validators.py<br/>normalize_*"]
            HTMLU["html_utils.py<br/>+ roadmap_html / portfolio_html"]
            REPW["report_writer.py<br/>save_html_report<br/>maybe_save_and_stamp"]
        end

        subgraph CROSS["Cross-cutting"]
            CONFIG["config.py<br/>env-driven settings"]
            LOGGER["logger.py<br/>RotatingFileHandler"]
            EXC["exceptions.py"]
        end
    end

    %% ───────── External AI providers + filesystem ─────────
    subgraph PROVIDERS["External AI providers"]
        GEMINI_API["Google Gemini API<br/>(generate_content_async, stream)"]
        OLLAMA_API["Ollama Local Server<br/>(localhost:11434)"]
    end

    LOGFILE[("logs/app.log<br/>rotating 5MB × 5")]
    REPORTS[("reports/<br/>roadmap_*.html<br/>portfolio_*.html")]

    %% ───────── Connections ─────────
    CLIENT -->|HTTP/JSON or multipart PDF| MAIN
    MAIN --> AUTH
    AUTH --> CAREER_R
    MAIN --> SKILL_R
    MAIN --> ROAD_R
    MAIN --> INT_R
    MAIN --> PORT_R
    MAIN --> RES_R

    CAREER_R --> S_CAREER
    SKILL_R --> S_SKILL
    ROAD_R --> S_ROAD
    INT_R --> S_INT
    PORT_R --> S_PORT
    RES_R --> S_RES

    S_CAREER -.uses.-> SVAL
    S_SKILL  -.uses.-> SVAL
    S_ROAD   -.uses.-> SVAL
    S_INT    -.uses.-> SVAL
    S_PORT   -.uses.-> SVAL

    CAREER_R --> CAREER_S
    SKILL_R --> SKILL_S
    ROAD_R --> ROAD_S
    INT_R --> INT_S
    PORT_R --> PORT_S
    RES_R --> RES_S

    CAREER_R -.Depends.-> DEPS
    SKILL_R -.Depends.-> DEPS
    ROAD_R -.Depends.-> DEPS
    INT_R -.Depends.-> DEPS
    PORT_R -.Depends.-> DEPS
    RES_R -.Depends.-> DEPS

    DEPS --> FACTORY
    FACTORY --> BASE
    BASE -.implements.-> GEMINI
    BASE -.implements.-> OLLAMA
    BASE -.implements.-> FALL
    FALL -.wraps.-> GEMINI
    FALL -.wraps.-> OLLAMA
    BASE -.returns.-> AIRESP

    CAREER_S --> BASE
    SKILL_S --> BASE
    ROAD_S --> BASE
    INT_S --> BASE
    PORT_S --> BASE
    RES_S --> BASE

    CAREER_S --> PROMPT
    SKILL_S  --> PROMPT
    ROAD_S   --> PROMPT
    INT_S    --> PROMPT
    PORT_S   --> PROMPT
    RES_S    --> PROMPT

    CAREER_S --> LLMCALL
    SKILL_S  --> LLMCALL
    ROAD_S   --> LLMCALL
    INT_S    --> LLMCALL
    PORT_S   --> LLMCALL
    RES_S    --> LLMCALL

    LLMCALL --> PARSE
    CAREER_S --> SKILLU
    SKILL_S  --> SKILLU
    ROAD_S   --> ROADU
    RES_S    --> PDFU

    PORT_S --> HTMLU
    ROAD_S --> HTMLU
    PORT_S --> REPW
    ROAD_S --> REPW
    REPW -.writes.-> REPORTS

    GEMINI -->|"HTTPS / SDK + streaming"| GEMINI_API
    OLLAMA -->|HTTP / NDJSON streaming| OLLAMA_API

    ENVFILE -.loaded by.-> CONFIG
    CONFIG -.read by.-> MAIN
    CONFIG -.read by.-> FACTORY
    CONFIG -.read by.-> GEMINI
    CONFIG -.read by.-> OLLAMA

    LOGGER -.used by.-> MAIN
    LOGGER -.used by.-> CAREER_S
    LOGGER -.used by.-> SKILL_S
    LOGGER -.used by.-> ROAD_S
    LOGGER -.used by.-> INT_S
    LOGGER -.used by.-> PORT_S
    LOGGER -.used by.-> RES_S
    LOGGER -.used by.-> LLMCALL
    LOGGER -.used by.-> GEMINI
    LOGGER -.used by.-> OLLAMA
    LOGGER -.used by.-> REPW
    LOGGER --> LOGFILE

    %% styling
    classDef ext fill:#fef3c7,stroke:#b45309,color:#000
    classDef api fill:#dbeafe,stroke:#1d4ed8,color:#000
    classDef svc fill:#dcfce7,stroke:#15803d,color:#000
    classDef ai fill:#fce7f3,stroke:#be185d,color:#000
    classDef util fill:#f3e8ff,stroke:#7e22ce,color:#000
    classDef cross fill:#e5e7eb,stroke:#374151,color:#000
    classDef provider fill:#fee2e2,stroke:#b91c1c,color:#000

    class CLIENT,ENVFILE,LOGFILE,REPORTS ext
    class CAREER_R,SKILL_R,ROAD_R,INT_R,PORT_R,RES_R,MAIN,AUTH api
    class CAREER_S,SKILL_S,ROAD_S,INT_S,PORT_S,RES_S svc
    class BASE,GEMINI,OLLAMA,FALL,AIRESP,DEPS,FACTORY ai
    class PROMPT,LLMCALL,PARSE,SKILLU,ROADU,PDFU,SVAL,HTMLU,REPW util
    class CONFIG,LOGGER,EXC cross
    class GEMINI_API,OLLAMA_API provider
```

## Component responsibilities

| Component | Responsibility |
|---|---|
| **main.py** | App bootstrap: FastAPI instance, CORS, 6 routers, global exception handlers (ValueError → 400, RequestValidationError → 422 with `jsonable_encoder`, generic → 500), `/health`, `/` |
| **verify_api_key** | API-key dependency, currently only on `/career/recommend` |
| **API routers** | Thin adapters — validate request DTO, instantiate service, translate exceptions to HTTP responses; accept `?include_meta=true` and (where applicable) `?save_html=true` |
| **Schemas** | Pydantic DTOs with **field validators** (strip + length cap + alpha-char check) and **cross-field validators** (e.g. role-in-skills collision) |
| **Service layer** | Orchestrates: build prompt → `call_ai_and_parse` → `raise_if_validation_error` → enrich → optionally `maybe_save_and_stamp` for HTML report |
| **dependencies.py / get_ai_client** | Factory + DI hook selecting Gemini / Ollama / Fallback chain from `AI_PROVIDER` + `AI_FALLBACK_PROVIDER` env vars |
| **BaseAIClient** | Abstract interface: `complete(prompt) -> AIResponse` and `stream(prompt) -> AsyncIterator[StreamChunk]` |
| **GeminiClient** | Wraps `google.generativeai` SDK; tenacity-backed retries on transient errors; supports streaming |
| **OllamaClient** | `httpx.AsyncClient` POST to local Ollama; tenacity-backed retries; supports NDJSON streaming |
| **FallbackAIClient** | Wraps `[primary, secondary]`; for `stream` only falls back if primary errors *before* yielding (no partial-state surprise to clients) |
| **AIResponse / StreamChunk** | DTOs bundling text with `LLMMeta` (model + token counts) |
| **prompt_utils** | Six prompt builders, each with a leading **VALIDATION** block instructing the LLM to return `{"validation_error": "..."}` for incoherent input |
| **llm_call** | `call_ai_and_parse(ai, prompt)` — single LLM call + log + parse boilerplate; `raise_if_validation_error(data)` — turns LLM-flagged errors into a `ValueError` the route maps to HTTP 400 |
| **parse_utils** | Robust JSON extraction (strip code fences, regex fallback, fix-up pass) |
| **skill_utils** | Deterministic matched/missing/extra + match score math |
| **roadmap_utils** | Normalize raw AI milestones to requested weekly timeline |
| **pdf_utils** | `extract_text_from_pdf` (pypdf); raises ValueError on image-only PDFs |
| **schema_validators** | `normalize_string_list`, `normalize_alpha_string`, `normalize_substantive_text` — used by every request schema's `@field_validator` |
| **html_utils + roadmap_html + portfolio_html** | Pure HTML renderers with `html.escape` on every user/AI field; shared `meta_footer` helper |
| **report_writer** | `save_html_report` (low-level), `save_roadmap_html` / `save_portfolio_html` (thin wrappers), `maybe_save_and_stamp` (called by services on opt-in) |
| **config.py** | `python-dotenv` loaded settings — `AI_PROVIDER`, `AI_FALLBACK_PROVIDER`, keys, URLs, host/port/debug |
| **logger.py** | Centralized `career_compass` logger with rotating file + console handlers |

## Pluggability points

- **Add a new AI provider**: subclass `BaseAIClient`, implement `complete` + `stream`, register in `_build_client()`. No service code changes.
- **Add a new feature endpoint**: create a Pydantic schema, a prompt with the standard VALIDATION block, a `*Service` calling `call_ai_and_parse` + `raise_if_validation_error`, and a thin router. Six services already follow this template.
- **Change reports directory**: `report_writer.DEFAULT_REPORTS_DIR` — monkeypatchable, also configurable per call via `reports_dir` argument.
