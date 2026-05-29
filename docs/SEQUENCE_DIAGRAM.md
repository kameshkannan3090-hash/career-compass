# Career Compass — Sequence Diagrams

Runtime call flows for each endpoint. The general pattern is:

`Client → FastAPI router → Pydantic validation → Service → prompt builder → call_ai_and_parse → raise_if_validation_error → enrichment → optional HTML write → response`

The same `call_ai_and_parse` + `raise_if_validation_error` shape repeats
across every service; the per-feature diagrams highlight only what differs.

---

## 1. Career Recommendation — `POST /career/recommend`

```mermaid
sequenceDiagram
    autonumber
    actor Client
    participant App as FastAPI (main.py)
    participant Auth as verify_api_key
    participant Router as career.router
    participant Pyd as CareerRecommendRequest<br/>(field + model validators)
    participant Svc as CareerRecommendService
    participant Prompt as build_career_recommend_prompt
    participant Helper as call_ai_and_parse
    participant AI as BaseAIClient (Gemini/Ollama/Fallback)
    participant LLM as External LLM
    participant Validate as raise_if_validation_error
    participant Skill as skill_utils

    Client->>App: POST /career/recommend (JSON)
    App->>Auth: verify_api_key()
    Auth-->>App: OK
    App->>Router: dispatch
    Router->>Pyd: instantiate CareerRecommendRequest
    alt structurally invalid (empty skill, punct-only role, role-in-skills, junior+20yrs, ...)
        Pyd-->>App: ValidationError
        App-->>Client: 422 Unprocessable Entity (handler uses jsonable_encoder)
    end
    Pyd-->>Router: validated DTO
    Router->>Svc: recommend(request, include_meta)

    Svc->>Prompt: build_career_recommend_prompt(request)
    Prompt-->>Svc: prompt (with VALIDATION block)
    Svc->>Helper: call_ai_and_parse(ai, prompt)
    Helper->>AI: ai.complete(prompt)
    AI->>LLM: HTTPS / SDK
    LLM-->>AI: raw text
    AI-->>Helper: AIResponse(text, meta)
    Helper-->>Svc: (data, meta)

    Svc->>Validate: raise_if_validation_error(data)
    alt LLM flagged semantic problem
        Validate-->>Svc: ValueError("…")
        Svc-->>Router: ValueError
        Router-->>App: HTTPException 400
        App-->>Client: 400 Bad Request (LLM message)
    end

    loop each recommendation item
        Svc->>Svc: _validate_recommendation
        Svc->>Skill: calculate_skill_gap / calculate_match_score
        Skill-->>Svc: gap + score
        Svc->>Svc: build CareerSuggestion
    end
    Svc->>Svc: sort by match_score desc
    Svc-->>Router: CareerRecommendResponse(... llm_meta if requested)
    Router-->>Client: 200 OK
```

---

## 2. Skill Gap Analysis — `POST /skill-gap/`

```mermaid
sequenceDiagram
    autonumber
    actor Client
    participant Router as skill_gap.router
    participant Pyd as SkillGapRequest
    participant Svc as SkillGapService
    participant Helper as call_ai_and_parse
    participant AI as BaseAIClient
    participant LLM as External LLM
    participant Validate as raise_if_validation_error
    participant Skill as skill_utils

    Client->>Router: POST /skill-gap/ (JSON)
    Router->>Pyd: instantiate (strip + cap + cross-field collision check)
    Pyd-->>Router: validated DTO  (or 422)
    Router->>Svc: analyze(request, include_meta)

    Svc->>Helper: call_ai_and_parse(ai, build_skill_gap_prompt(req))
    Helper->>AI: ai.complete(prompt)
    AI->>LLM: generate
    LLM-->>AI: raw
    AI-->>Helper: AIResponse
    Helper-->>Svc: (data, meta)

    Svc->>Validate: raise_if_validation_error(data)
    Note over Validate: 400 if LLM flags gibberish skills / fake role

    Svc->>Skill: calculate_skill_gap / calculate_match_score
    Skill-->>Svc: matched / missing / extra + score

    loop each prioritised gap
        Svc->>Svc: filter to missing-only, coerce priority
    end
    Svc->>Svc: sort by priority rank
    Svc-->>Router: SkillGapResponse (+ llm_meta if requested)
    Router-->>Client: 200 OK
```

---

## 3. Roadmap (non-stream) — `POST /roadmap/`

```mermaid
sequenceDiagram
    autonumber
    actor Client
    participant Router as roadmap.router
    participant Pyd as RoadmapRequest
    participant Svc as RoadmapService
    participant Helper as call_ai_and_parse
    participant AI as BaseAIClient
    participant LLM
    participant Validate as raise_if_validation_error
    participant Assemble as assemble_roadmap
    participant Report as save_roadmap_html

    Client->>Router: POST /roadmap/?include_meta&save_html (JSON)
    Router->>Pyd: instantiate (strip + cap + target-in-gaps check)
    Pyd-->>Router: validated DTO  (or 422)
    Router->>Svc: generate(request, include_meta, save_html)

    Svc->>Helper: call_ai_and_parse(ai, build_roadmap_prompt(req))
    Helper->>AI: complete
    AI->>LLM: generate
    LLM-->>AI: raw
    AI-->>Helper: AIResponse
    Helper-->>Svc: (data, meta)
    Svc->>Validate: raise_if_validation_error(data)

    Svc->>Assemble: normalize milestones to timeline_weeks
    Assemble-->>Svc: weekly list
    Svc->>Svc: build RoadmapResponse

    opt save_html=true
        Svc->>Report: save_roadmap_html(response)
        Report-->>Svc: path
        Svc->>Svc: response.html_report_path = str(path)
    end

    Svc-->>Router: RoadmapResponse (llm_meta? html_report_path?)
    Router-->>Client: 200 OK
```

---

## 4. Roadmap (streaming) — `POST /roadmap/stream`

```mermaid
sequenceDiagram
    autonumber
    actor Client
    participant Router as roadmap.router (/stream)
    participant Svc as RoadmapService<br/>(generate_stream)
    participant AI as BaseAIClient.stream
    participant LLM
    participant Validate as raise_if_validation_error
    participant Report as save_roadmap_html

    Client->>Router: POST /roadmap/stream
    Router->>Svc: generate_stream(request, include_meta, save_html)
    Svc->>AI: ai.stream(prompt)
    AI->>LLM: stream=True

    loop per chunk
        LLM-->>AI: token delta + (final: usage_metadata)
        AI-->>Svc: StreamChunk(text=delta, meta?)
        Svc-->>Router: {"event": "token", "data": {"text": delta}}
        Router-->>Client: SSE frame: event:token / data:{...}
    end

    Note over Svc: After stream ends, accumulate parts → parse JSON
    Svc->>Validate: raise_if_validation_error(parsed_data)
    alt LLM flagged invalid → SSE error event 400
        Svc-->>Router: ValueError → caught by event_source
        Router-->>Client: event: error / data: {"code":400,"detail":"..."}
    else valid
        Svc->>Svc: build RoadmapResponse + assemble_roadmap
        opt save_html=true
            Svc->>Report: save_roadmap_html(response)
            Svc->>Svc: stamp html_report_path
        end
        Svc-->>Router: {"event": "result", "data": <response>}
        Router-->>Client: event: result / data: {...}
    end
```

---

## 5. Interview Evaluation — `POST /interview/`

```mermaid
sequenceDiagram
    autonumber
    actor Client
    participant Router as interview.router
    participant Pyd as InterviewRequest
    participant Svc as InterviewService
    participant Helper as call_ai_and_parse
    participant AI as BaseAIClient
    participant LLM
    participant Validate as raise_if_validation_error

    Client->>Router: POST /interview/ (JSON)
    Router->>Pyd: instantiate (role alpha-check, question/answer substantive-text check)
    Pyd-->>Router: validated DTO  (or 422)
    Router->>Svc: evaluate(request, include_meta)

    Svc->>Helper: call_ai_and_parse(ai, build_interview_prompt(req))
    Helper->>AI: complete
    AI->>LLM: generate
    LLM-->>AI: raw
    AI-->>Helper: AIResponse
    Helper-->>Svc: (data, meta)
    Svc->>Validate: raise_if_validation_error(data)
    Note over Validate: 400 if LLM flags non-answer / off-topic / fake role

    loop each score_breakdown item
        Svc->>Svc: _validate_dimension, _coerce_score
    end
    alt breakdown non-empty
        Svc->>Svc: overall_score = round(avg(scores))
    else
        Svc->>Svc: overall_score = _coerce_score(data["overall_score"])
    end
    Svc->>Svc: verdict = _derive_verdict(overall_score)
    Svc-->>Router: InterviewResponse (+ llm_meta if requested)
    Router-->>Client: 200 OK
```

---

## 6. Portfolio — `POST /portfolio/`

```mermaid
sequenceDiagram
    autonumber
    actor Client
    participant Router as portfolio.router
    participant Pyd as PortfolioRequest
    participant Svc as PortfolioService
    participant Helper as call_ai_and_parse
    participant AI as BaseAIClient
    participant LLM
    participant Validate as raise_if_validation_error
    participant Report as save_portfolio_html

    Client->>Router: POST /portfolio/?include_meta&save_html
    Router->>Pyd: instantiate (name/goal alpha-check, goal-in-skills cross-field)
    Pyd-->>Router: validated DTO  (or 422)
    Router->>Svc: generate(request, include_meta, save_html)

    Svc->>Helper: call_ai_and_parse(ai, build_portfolio_prompt(req))
    Helper->>AI: complete
    AI->>LLM: generate
    LLM-->>AI: raw
    AI-->>Helper: AIResponse
    Helper-->>Svc: (data, meta)
    Svc->>Validate: raise_if_validation_error(data)

    loop each raw project item
        Svc->>Svc: _build_project (validate, coerce difficulty)
    end
    Svc->>Svc: build PortfolioResponse

    opt save_html=true
        Svc->>Report: save_portfolio_html(response)
        Report-->>Svc: path
        Svc->>Svc: stamp html_report_path
    end

    Svc-->>Router: PortfolioResponse
    Router-->>Client: 200 OK
```

---

## 7. Resume — `POST /resume/analyze`

```mermaid
sequenceDiagram
    autonumber
    actor Client
    participant Router as resume.router
    participant Svc as ResumeAnalyzerService
    participant PDF as extract_text_from_pdf
    participant Helper as call_ai_and_parse
    participant AI as BaseAIClient
    participant LLM
    participant Validate as raise_if_validation_error

    Client->>Router: POST /resume/analyze (multipart PDF)
    Router->>Router: validate content-type / extension
    Router->>Router: read bytes, reject if empty or >5 MB
    Router->>Svc: analyze(file_bytes, filename, include_meta)

    Svc->>PDF: extract_text_from_pdf(bytes)
    alt PDF has no extractable text
        PDF-->>Svc: ValueError("scanned image…")
        Svc-->>Router: ValueError → HTTPException 400
    end
    PDF-->>Svc: trimmed text

    Svc->>Helper: call_ai_and_parse(ai, build_resume_prompt(text, filename))
    Helper->>AI: complete
    AI->>LLM: generate
    LLM-->>AI: raw
    AI-->>Helper: AIResponse
    Helper-->>Svc: (data, meta)
    Svc->>Validate: raise_if_validation_error(data)
    Note over Validate: 400 if LLM flags "PDF is not a resume"

    Svc->>Svc: build ResumeResponse (extract_list_field on every list)
    Svc-->>Router: ResumeResponse (+ llm_meta if requested)
    Router-->>Client: 200 OK
```

---

## 8. Cross-cutting error path

```mermaid
sequenceDiagram
    autonumber
    actor Client
    participant Router
    participant Pyd as Request schema
    participant Svc as Service
    participant Helper as call_ai_and_parse
    participant AI
    participant LLM
    participant Validate as raise_if_validation_error
    participant Handler as global exception handlers

    Client->>Router: POST /…
    alt Pydantic field/model validator fails
        Pyd--xRouter: RequestValidationError
        Router-->>Handler: caught by validation_exception_handler
        Handler-->>Client: 422 + jsonable_encoder(errors)
    else AI provider transient/permanent error
        Svc->>Helper: call
        Helper->>AI: complete
        AI->>LLM: request
        LLM--xAI: timeout / 5xx / safety block
        AI-->>Helper: RuntimeError or ValueError
        alt ValueError (safety / blocked)
            Helper-->>Svc: ValueError propagates
            Svc-->>Router: ValueError
            Router-->>Handler: HTTPException 400
            Handler-->>Client: 400 Bad Request
        else RuntimeError (provider down, etc.)
            Helper-->>Svc: RuntimeError
            Svc-->>Router: Exception
            Router-->>Handler: HTTPException 500
            Handler-->>Client: 500 Internal Server Error
        end
    else LLM-flagged semantic invalid
        Helper-->>Svc: (data, meta)
        Svc->>Validate: detects validation_error key
        Validate-->>Svc: ValueError("LLM-supplied detail")
        Svc-->>Router: ValueError
        Router-->>Handler: HTTPException 400
        Handler-->>Client: 400 + LLM's user-facing message
    end
```