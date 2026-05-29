# Career Compass — Class Diagram

The static structure of the application: the abstract `BaseAIClient` and its
concrete + composite implementations, the six service classes that wrap it,
and the Pydantic request/response models the services operate on.

Utility *modules* (prompt builders, parsers, HTML renderers, report writers,
schema validator helpers, PDF text extraction, etc.) are deliberately
omitted; they're plain free functions, not classes.

```mermaid
classDiagram
    %% ────────── AI layer ──────────
    class BaseAIClient {
        <<abstract>>
        +complete(prompt: str) AIResponse
        +stream(prompt: str) AsyncIterator~StreamChunk~
    }

    class GeminiClient {
        -model: GenerativeModel
        +__init__()
        +complete(prompt) AIResponse
        +stream(prompt) AsyncIterator~StreamChunk~
    }

    class OllamaClient {
        -model: str
        -base_url: str
        -timeout: float
        +__init__()
        +complete(prompt) AIResponse
        +stream(prompt) AsyncIterator~StreamChunk~
    }

    class FallbackAIClient {
        -clients: list~BaseAIClient~
        +__init__(clients)
        +complete(prompt) AIResponse
        +stream(prompt) AsyncIterator~StreamChunk~
    }

    BaseAIClient <|-- GeminiClient
    BaseAIClient <|-- OllamaClient
    BaseAIClient <|-- FallbackAIClient
    FallbackAIClient o-- BaseAIClient : wraps N

    %% AI-layer DTOs (Pydantic models, not utility modules)
    class AIResponse {
        +text: str
        +meta: LLMMeta
    }
    class StreamChunk {
        +text: str
        +meta: Optional~LLMMeta~
    }
    class LLMMeta {
        +model: str
        +prompt_tokens: int
        +completion_tokens: int
        +total_tokens: int
    }
    BaseAIClient ..> AIResponse  : returns
    BaseAIClient ..> StreamChunk : yields
    AIResponse   o-- LLMMeta
    StreamChunk  o-- LLMMeta

    %% ────────── Service layer ──────────
    class CareerRecommendService {
        -ai: BaseAIClient
        +__init__(ai_client)
        +recommend(request, include_meta) CareerRecommendResponse
    }
    class SkillGapService {
        -ai: BaseAIClient
        +__init__(ai_client)
        +analyze(request, include_meta) SkillGapResponse
    }
    class RoadmapService {
        -ai: BaseAIClient
        +__init__(ai_client)
        +generate(request, include_meta, save_html) RoadmapResponse
        +generate_stream(request, include_meta, save_html) AsyncIterator~dict~
    }
    class InterviewService {
        -ai: BaseAIClient
        +__init__(ai_client)
        +evaluate(request, include_meta) InterviewResponse
    }
    class PortfolioService {
        -ai: BaseAIClient
        +__init__(ai_client)
        +generate(request, include_meta, save_html) PortfolioResponse
    }
    class ResumeAnalyzerService {
        -ai: BaseAIClient
        -max_chars: int
        +__init__(ai_client, max_chars)
        +analyze(file_bytes, file_name, include_meta) ResumeResponse
    }

    CareerRecommendService --> BaseAIClient : uses
    SkillGapService        --> BaseAIClient : uses
    RoadmapService         --> BaseAIClient : uses
    InterviewService       --> BaseAIClient : uses
    PortfolioService       --> BaseAIClient : uses
    ResumeAnalyzerService  --> BaseAIClient : uses

    %% ────────── Career schemas ──────────
    class CareerRecommendRequest {
        +current_role: str
        +skills: list~str~
        +years_experience: int
        +interests: list~str~
        +preferred_industries: list~str~
        +experience_level: Literal
    }
    class CareerSuggestion {
        +role: str
        +industry: str
        +reasoning: str
        +required_skills: list~str~
        +missing_skills: list~str~
        +match_score: float
        +estimated_transition_months: int
    }
    class CareerRecommendResponse {
        +recommendations: list~CareerSuggestion~
        +total: int
        +based_on_skills: list~str~
        +llm_meta: Optional~LLMMeta~
    }
    CareerRecommendResponse "1" o-- "*" CareerSuggestion
    CareerRecommendResponse o-- LLMMeta
    CareerRecommendService ..> CareerRecommendRequest  : consumes
    CareerRecommendService ..> CareerRecommendResponse : produces

    %% ────────── Skill-gap schemas ──────────
    class SkillGapRequest {
        +current_skills: list~str~
        +target_role: str
        +experience_level: Literal
    }
    class SkillPriority {
        +skill: str
        +priority: Literal
        +reason: str
    }
    class SkillGapResponse {
        +target_role: str
        +experience_level: str
        +matched_skills: list~str~
        +missing_skills: list~str~
        +extra_skills: list~str~
        +match_score: float
        +match_percentage: int
        +prioritised_gaps: list~SkillPriority~
        +summary: str
        +next_step: str
        +llm_meta: Optional~LLMMeta~
    }
    SkillGapResponse "1" o-- "*" SkillPriority
    SkillGapResponse o-- LLMMeta
    SkillGapService ..> SkillGapRequest  : consumes
    SkillGapService ..> SkillGapResponse : produces

    %% ────────── Roadmap schemas ──────────
    class RoadmapRequest {
        +skill_gaps: list~str~
        +target_role: str
        +timeline_weeks: int
    }
    class WeeklyMilestone {
        +week: int
        +focus: str
        +skills: list~str~
        +resources: list~str~
        +deliverable: str
    }
    class RoadmapResponse {
        +target_role: str
        +timeline_weeks: int
        +total_skills: int
        +milestones: list~WeeklyMilestone~
        +summary: str
        +tips: list~str~
        +llm_meta: Optional~LLMMeta~
        +html_report_path: Optional~str~
    }
    RoadmapResponse "1" o-- "*" WeeklyMilestone
    RoadmapResponse o-- LLMMeta
    RoadmapService ..> RoadmapRequest  : consumes
    RoadmapService ..> RoadmapResponse : produces

    %% ────────── Interview schemas ──────────
    class InterviewRequest {
        +role: str
        +question: str
        +user_answer: str
        +difficulty: Literal
    }
    class ScoreDimension {
        +dimension: str
        +score: int
        +feedback: str
    }
    class InterviewResponse {
        +role: str
        +question: str
        +difficulty: str
        +overall_score: int
        +score_breakdown: list~ScoreDimension~
        +strengths: list~str~
        +improvements: list~str~
        +model_answer: str
        +follow_up_questions: list~str~
        +verdict: Literal
        +llm_meta: Optional~LLMMeta~
    }
    InterviewResponse "1" o-- "*" ScoreDimension
    InterviewResponse o-- LLMMeta
    InterviewService ..> InterviewRequest  : consumes
    InterviewService ..> InterviewResponse : produces

    %% ────────── Portfolio schemas ──────────
    class PortfolioRequest {
        +name: str
        +education: str
        +skills: list~str~
        +interests: list~str~
        +experience: int
        +location: str
        +goal: str
    }
    class PortfolioProject {
        +title: str
        +description: str
        +difficulty: Literal
        +estimated_time: str
        +technologies: list~str~
        +skills_showcased: list~str~
        +why_valuable: str
        +resources: list~str~
    }
    class PortfolioResponse {
        +name: str
        +goal: str
        +projects: list~PortfolioProject~
        +portfolio_tips: list~str~
        +github_best_practices: list~str~
        +llm_meta: Optional~LLMMeta~
        +html_report_path: Optional~str~
    }
    PortfolioResponse "1" o-- "*" PortfolioProject
    PortfolioResponse o-- LLMMeta
    PortfolioService ..> PortfolioRequest  : consumes
    PortfolioService ..> PortfolioResponse : produces

    %% ────────── Resume schemas ──────────
    %% Resume has no request schema — the input is an UploadFile (PDF bytes).
    class ResumeResponse {
        +summary: str
        +strengths: list~str~
        +improvements: list~str~
        +missing_keywords: list~str~
        +action_steps: list~str~
        +llm_meta: Optional~LLMMeta~
    }
    ResumeResponse o-- LLMMeta
    ResumeAnalyzerService ..> ResumeResponse : produces
```

## Key relationships

| Relationship | Meaning |
|---|---|
| `BaseAIClient ←──── GeminiClient / OllamaClient / FallbackAIClient` | Strategy pattern; concrete clients implement `complete()` + `stream()` |
| `FallbackAIClient o── BaseAIClient` | Composite: wraps an ordered list of underlying clients; on failure before first yield it falls back to the next |
| `Service ──> BaseAIClient` | Services hold an injected client; constructor parameter, no global state |
| `Service ..> Request` / `Service ..> Response` | Each service consumes a typed `*Request` and produces a typed `*Response` |
| `Response o── LLMMeta` | Every response model carries an *optional* `llm_meta` populated when the route is hit with `?include_meta=true` |
| `RoadmapResponse / PortfolioResponse o── html_report_path` | These two responses also carry an optional `html_report_path` populated when `?save_html=true` |