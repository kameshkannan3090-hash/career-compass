# Career Compass — Data Flow Diagrams (DFD)

How data moves through the system — from external entities, through internal
processes, to data stores and back. Level-0 context, Level-1 system, then
one Level-2 DFD per feature endpoint.

---

## Level 0 — Context

```mermaid
flowchart LR
    USER([User / Client App])
    SYSTEM(["Career Compass<br/>AI Backend"])
    GEMINI([Google Gemini API])
    OLLAMA([Ollama Local Server])
    LOGS[("logs/app.log")]
    REPORTS[("reports/<br/>roadmap_*.html<br/>portfolio_*.html")]
    ENV[(".env")]

    USER -->|"Profile / skills / target_role /<br/>question + answer / PDF resume"| SYSTEM
    SYSTEM -->|"JSON: analysis, scores, milestones,<br/>projects, feedback, llm_meta?,<br/>html_report_path?"| USER
    SYSTEM -->|"text/event-stream<br/>(roadmap streaming only)"| USER

    SYSTEM -->|"prompt + stream=true/false"| GEMINI
    GEMINI -->|raw text / SSE chunks| SYSTEM
    SYSTEM -->|"prompt + stream=true/false"| OLLAMA
    OLLAMA -->|raw text / NDJSON chunks| SYSTEM

    ENV -->|"config, keys, AI_FALLBACK_PROVIDER"| SYSTEM
    SYSTEM -->|"events, errors"| LOGS
    SYSTEM -->|"rendered HTML (opt-in)"| REPORTS
```

---

## Level 1 — System data flow (all endpoints)

```mermaid
flowchart TB
    USER([Client])

    P1(["1.0<br/>Validate request<br/>(Pydantic + cross-field)"])
    P2(["2.0<br/>Route to feature service"])
    P3(["3.0<br/>Build prompt<br/>(with VALIDATION block)"])
    P4(["4.0<br/>Call AI provider<br/>(complete or stream)"])
    P5(["5.0<br/>Parse JSON response"])
    P6(["6.0<br/>raise_if_validation_error<br/>(LLM-flagged ValueError)"])
    P7(["7.0<br/>Enrich / score / assemble"])
    P8(["8.0<br/>Optional: save HTML report<br/>(?save_html=true)"])
    P9(["9.0<br/>Serialize response DTO"])

    ENV[(".env / config")]
    LOG[("logs/app.log")]
    REPORTS[("reports/")]
    GEMINI([Gemini API])
    OLLAMA([Ollama API])

    USER -->|HTTP body / multipart PDF| P1
    ENV -->|"AI_PROVIDER, AI_FALLBACK_PROVIDER,<br/>keys, URLs"| P4
    P1 -.422 on bad structure.-> USER
    P1 -->|"validated DTO"| P2
    P2 -->|"request"| P3
    P3 -->|"prompt"| P4
    P4 -->|prompt| GEMINI
    GEMINI -->|raw text / chunks| P4
    P4 -->|prompt| OLLAMA
    OLLAMA -->|raw text / chunks| P4
    P4 -->|raw text| P5
    P5 -->|parsed dict| P6
    P6 -.400 on validation_error.-> USER
    P6 -->|valid dict| P7
    P7 -->|response object| P8
    P8 -.writes HTML file.-> REPORTS
    P8 -->|"response (+ html_report_path?)"| P9
    P9 -->|HTTP 200 / SSE| USER

    P1 -.422 errors.-> LOG
    P4 -.calls + transient errors.-> LOG
    P5 -.parse errors.-> LOG
    P6 -.400 reason.-> LOG
    P7 -.dropped items.-> LOG
    P8 -.OSError caught.-> LOG
```

---

## Level 2 — Career Recommendation

```mermaid
flowchart LR
    USER([Client])

    subgraph PIPELINE["Career recommend pipeline"]
        V[Validate CareerRecommendRequest<br/>field + cross-field validators]
        BP[build_career_recommend_prompt]
        AI[ai.complete]
        PJ[parse_json_response]
        VE[raise_if_validation_error]
        VAL[_validate_recommendation per item]
        GAP[calculate_skill_gap]
        SC[calculate_match_score]
        EN[Build CareerSuggestion + coerce months]
        SORT[Sort by match_score desc]
        RESP[CareerRecommendResponse]
    end

    LLM([LLM Provider])

    USER -->|"current_role, skills, years_experience,<br/>interests, preferred_industries,<br/>experience_level"| V
    V --> BP
    BP -->|"prompt + VALIDATION block"| AI
    AI -->|prompt| LLM
    LLM -->|raw text| AI
    AI -->|"AIResponse(text, meta)"| PJ
    PJ -->|dict| VE
    VE -.400 if validation_error.-> USER
    VE --> VAL
    VAL -->|validated item| GAP
    GAP -->|matched/missing/extra| EN
    VAL --> SC
    SC -->|score| EN
    EN --> SORT
    SORT --> RESP
    RESP -->|"recommendations[], total,<br/>based_on_skills, llm_meta?"| USER
```

---

## Level 2 — Skill Gap

```mermaid
flowchart LR
    USER([Client])

    subgraph PIPELINE["Skill gap pipeline"]
        V[Validate SkillGapRequest]
        BP[build_skill_gap_prompt]
        AI[ai.complete]
        PJ[parse_json_response]
        VE[raise_if_validation_error]
        GAP[calculate_skill_gap]
        SC[calculate_match_score]
        PRI[Filter & coerce prioritised_gaps<br/>missing-only, deduped]
        SORT[Sort by priority rank]
        PCT[match_percentage = round score × 100]
        RESP[SkillGapResponse]
    end

    LLM([LLM Provider])

    USER -->|"current_skills, target_role,<br/>experience_level"| V
    V --> BP
    BP --> AI
    AI -->|prompt| LLM
    LLM -->|raw| AI
    AI --> PJ
    PJ --> VE
    VE -.400 if validation_error.-> USER
    VE -->|"required_skills, prioritised_gaps,<br/>summary, next_step"| GAP
    VE --> SC
    VE --> PRI
    GAP -->|matched/missing/extra| RESP
    SC -->|score| PCT
    PCT --> RESP
    PRI --> SORT
    SORT --> RESP
    RESP -->|"matched/missing/extra,<br/>match_score, match_percentage,<br/>prioritised_gaps, summary, next_step,<br/>llm_meta?"| USER
```

---

## Level 2 — Roadmap (non-streaming with optional HTML write)

```mermaid
flowchart LR
    USER([Client])

    subgraph PIPELINE["Roadmap pipeline"]
        V[Validate RoadmapRequest]
        BP[build_roadmap_prompt]
        AI[ai.complete]
        PJ[parse_json_response]
        VE[raise_if_validation_error]
        FILT[Filter milestones<br/>dict-only]
        ASM[assemble_roadmap<br/>normalize to weeks]
        BUILD[WeeklyMilestone per week]
        RESP[RoadmapResponse]
        SAVE{save_html?}
        WRITE[render_roadmap_html<br/>+ save_html_report]
    end

    LLM([LLM Provider])
    DISK[("reports/roadmap_*.html")]

    USER -->|"skill_gaps, target_role, timeline_weeks"| V
    V --> BP
    BP --> AI
    AI -->|prompt| LLM
    LLM -->|raw| AI
    AI --> PJ
    PJ --> VE
    VE -.400.-> USER
    VE --> FILT
    FILT --> ASM
    ASM --> BUILD
    BUILD --> RESP
    PJ -->|"summary, tips"| RESP
    RESP --> SAVE
    SAVE -- yes --> WRITE
    WRITE -.write HTML.-> DISK
    WRITE -->|abs path| RESP
    SAVE -- no --> USER
    RESP -->|"milestones[], summary, tips[],<br/>llm_meta?, html_report_path?"| USER
```

---

## Level 2 — Roadmap (streaming)

```mermaid
flowchart LR
    USER([Client])

    subgraph PIPELINE["Roadmap streaming pipeline"]
        V[Validate RoadmapRequest]
        BP[build_roadmap_prompt]
        ST[ai.stream]
        ACC[Accumulate text<br/>+ track last_meta]
        TOK[Yield event:token per chunk]
        PJ[parse_json_response on full text]
        VE[raise_if_validation_error]
        ASM[assemble_roadmap]
        BUILD[Build RoadmapResponse]
        SAVE{save_html?}
        WRITE[render_roadmap_html<br/>+ save_html_report]
        RES[Yield event:result]
    end

    LLM([LLM Provider])
    DISK[("reports/")]
    CLIENT_SSE[/SSE channel/]

    USER -->|"POST /roadmap/stream"| V
    V --> BP
    BP --> ST
    ST -->|stream=true| LLM
    LLM -->|"token chunks + final usage_metadata"| ST
    ST --> ACC
    ACC --> TOK
    TOK --> CLIENT_SSE
    CLIENT_SSE -->|"event: token<br/>data: {text}"| USER
    ACC --> PJ
    PJ --> VE
    VE -.error event 400.-> USER
    VE --> ASM
    ASM --> BUILD
    BUILD --> SAVE
    SAVE -- yes --> WRITE
    WRITE -.write HTML.-> DISK
    WRITE -->|path| BUILD
    SAVE -- no --> RES
    BUILD --> RES
    RES -->|"event: result<br/>data: {RoadmapResponse}"| USER
```

---

## Level 2 — Interview

```mermaid
flowchart LR
    USER([Client])

    subgraph PIPELINE["Interview pipeline"]
        V[Validate InterviewRequest<br/>substantive-text checks]
        BP[build_interview_prompt]
        AI[ai.complete]
        PJ[parse_json_response]
        VE[raise_if_validation_error]
        DIM[Validate + coerce score_breakdown items]
        AVG{breakdown empty?}
        AVG_Y[overall = round avg scores]
        AVG_N[overall = _coerce_score data overall_score]
        VER[_derive_verdict]
        OTHER[Coerce strengths / improvements /<br/>model_answer / follow_up_questions]
        RESP[InterviewResponse]
    end

    LLM([LLM Provider])

    USER -->|"role, question, user_answer, difficulty"| V
    V --> BP
    BP --> AI
    AI -->|prompt| LLM
    LLM -->|raw| AI
    AI --> PJ
    PJ --> VE
    VE -.400.-> USER
    VE --> DIM
    DIM --> AVG
    AVG -- "No" --> AVG_Y
    AVG -- "Yes" --> AVG_N
    AVG_Y --> VER
    AVG_N --> VER
    VE --> OTHER
    VER --> RESP
    OTHER --> RESP
    DIM --> RESP
    RESP -->|"overall_score, score_breakdown[],<br/>strengths, improvements,<br/>model_answer, follow_up_questions,<br/>verdict, llm_meta?"| USER
```

---

## Level 2 — Portfolio

```mermaid
flowchart LR
    USER([Client])

    subgraph PIPELINE["Portfolio pipeline"]
        V[Validate PortfolioRequest<br/>+ goal-in-skills cross-field]
        BP[build_portfolio_prompt]
        AI[ai.complete]
        PJ[parse_json_response]
        VE[raise_if_validation_error]
        BUILD_P[_build_project per item<br/>coerce difficulty / extract_list_field]
        RESP[PortfolioResponse]
        SAVE{save_html?}
        WRITE[render_portfolio_html<br/>+ save_html_report]
    end

    LLM([LLM Provider])
    DISK[("reports/portfolio_*.html")]

    USER -->|"name, education, skills, interests,<br/>experience, location, goal"| V
    V --> BP
    BP --> AI
    AI -->|prompt| LLM
    LLM -->|raw| AI
    AI --> PJ
    PJ --> VE
    VE -.400.-> USER
    VE --> BUILD_P
    BUILD_P --> RESP
    PJ -->|"portfolio_tips,<br/>github_best_practices"| RESP
    RESP --> SAVE
    SAVE -- yes --> WRITE
    WRITE -.write HTML.-> DISK
    WRITE -->|path| RESP
    SAVE -- no --> USER
    RESP -->|"projects[], portfolio_tips[],<br/>github_best_practices[],<br/>llm_meta?, html_report_path?"| USER
```

---

## Level 2 — Resume

```mermaid
flowchart LR
    USER([Client])

    subgraph PIPELINE["Resume pipeline"]
        RV[Route validation<br/>content-type, size, empty file]
        PDF[extract_text_from_pdf<br/>pypdf]
        BP[build_resume_prompt]
        AI[ai.complete]
        PJ[parse_json_response]
        VE[raise_if_validation_error]
        BUILD[Build ResumeResponse<br/>extract_list_field on lists]
        RESP[ResumeResponse]
    end

    LLM([LLM Provider])

    USER -->|"multipart PDF upload"| RV
    RV -.400 / 413.-> USER
    RV -->|"file_bytes, filename"| PDF
    PDF -.400 if no extractable text.-> USER
    PDF -->|trimmed text| BP
    BP --> AI
    AI -->|prompt| LLM
    LLM -->|raw| AI
    AI --> PJ
    PJ --> VE
    VE -.400 if 'not a resume'.-> USER
    VE --> BUILD
    BUILD --> RESP
    RESP -->|"summary, strengths, improvements,<br/>missing_keywords, action_steps, llm_meta?"| USER
```

---

## Data stores summary

| Store | Type | Read by | Written by |
|---|---|---|---|
| `.env` | File (key-value) | `config.py` at startup | Operator |
| `logs/app.log` | Rolling file (5 MB × 5) | — | All modules via `logger` |
| `reports/` | Filesystem directory | User (open files in browser) | `save_html_report` on `?save_html=true` |
| External LLM state | Remote (Gemini / Ollama) | All services via `BaseAIClient` | LLM provider |

## Data transformations summary

1. **HTTP / multipart → Pydantic DTO** — FastAPI auto-validates against the schema's field + cross-field validators. Failures raise `RequestValidationError` → HTTP 422 (with `jsonable_encoder` so embedded `ValueError`s serialise).
2. **DTO → prompt string** — `prompt_utils` interpolates fields into instruction templates that lead with a `VALIDATION` block.
3. **Prompt → raw LLM text** — `BaseAIClient.complete` / `stream` returns provider-specific raw text or a chunked stream.
4. **Raw text → dict** — `parse_json_response` strips code fences, falls back to regex extraction + repair.
5. **dict → ValueError if LLM flagged** — `raise_if_validation_error(data)` checks for `validation_error` key; routes map to HTTP 400.
6. **dict → enriched domain objects** — services apply validation, coercion, set math, sorting.
7. **(Optional) Response → HTML on disk** — `save_html_report` writes a styled, self-contained `.html` to `reports/`; path stamped on the response.
8. **Domain objects → response DTO → HTTP JSON or SSE** — Pydantic serializes back to the client.
