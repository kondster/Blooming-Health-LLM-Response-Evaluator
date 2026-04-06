from pydantic import BaseModel, Field


# --- Shared ---

class ConversationMessage(BaseModel):
    role: str
    content: str


class EvaluationContext(BaseModel):
    conversation_history: list[ConversationMessage] = Field(default_factory=list)
    current_directive: str | None = None
    directive: str | None = None
    user_input: str

    @property
    def effective_directive(self) -> str:
        return self.current_directive or self.directive or ""


class ResponseMetadata(BaseModel):
    agent_id: str | None = None
    prompt_version: str | None = None
    model: str | None = None


# --- Evaluate ---

class DimensionResult(BaseModel):
    score: float
    reasoning: str


class EvaluateRequest(BaseModel):
    context: EvaluationContext
    response: str
    metadata: ResponseMetadata | None = None


class EvaluateResponse(BaseModel):
    overall_score: float
    dimensions: dict[str, DimensionResult]
    flags: list[str]
    suggestions: list[str]


class BatchEvaluateRequest(BaseModel):
    evaluations: list[EvaluateRequest]


class AggregateStats(BaseModel):
    mean_overall_score: float
    dimension_averages: dict[str, float]
    total_evaluated: int
    flagged_count: int


class BatchEvaluateResponse(BaseModel):
    results: list[EvaluateResponse]
    aggregate: AggregateStats


# --- Compare ---

class CompareContext(BaseModel):
    directive: str
    conversation_history: list[ConversationMessage] = Field(default_factory=list)
    user_input: str


class CompareRequest(BaseModel):
    context: CompareContext
    response_a: str
    response_b: str


class DimensionComparison(BaseModel):
    winner: str  # "a", "b", or "tie"
    reasoning: str


class CompareResponse(BaseModel):
    winner: str  # "a", "b", or "tie"
    comparison: dict[str, DimensionComparison]
    recommendation: str


# --- Improve ---

class ImproveRequest(BaseModel):
    context: EvaluationContext
    response: str
    metadata: ResponseMetadata | None = None


class ImproveResponse(BaseModel):
    original_score: float
    improved_response: str
    improved_score: float
    changes_made: list[str]
