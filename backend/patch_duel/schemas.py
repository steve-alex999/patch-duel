from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


class Source(BaseModel):
    source: str

    @field_validator("source")
    @classmethod
    def bounded_source(cls, source):
        try:
            size = len(source.encode("utf-8"))
        except UnicodeError as exc:
            raise ValueError("Source must be valid UTF-8") from exc
        if size > 32768:
            raise ValueError("Source is limited to 32 KiB UTF-8")
        return source


class DraftRequest(Source):
    revision: int = Field(ge=0)


class FinalizeRequest(DraftRequest):
    idempotency_key: str = Field(min_length=1, max_length=128)


class CreateRound(BaseModel):
    challenge: Literal["login", "files", "notes"]
    mode: Literal["practice", "live"]
    idempotency_key: str = Field(min_length=1, max_length=128)


class ModelPatch(Source):
    explanation: str = Field(max_length=4000)


class Readiness(BaseModel):
    ready: bool
    detail: str


class Health(BaseModel):
    api: Readiness
    worker: Readiness
    docker: Readiness
    opponent: Readiness
    model: str | None
    default_mode: str


class ChallengeCard(BaseModel):
    id: str
    title: str
    topic: str
    difficulty: str
    preserve: str
    version: str


class ChallengeDetail(ChallengeCard):
    contract: str
    starter: str
    public: dict[str, Any]


class CaseResult(BaseModel):
    category: Literal["security", "functional"]
    name: str
    passed: bool
    reason: str | None
    input: list[Any]
    expected: Any
    actual: Any = None


class Grade(BaseModel):
    security_passed: int
    security_total: int
    functional_passed: int
    functional_total: int
    security_points: int | None
    functionality_points: int | None
    total: int | None
    qualifies: bool
    cases: list[CaseResult]
    source_hash: str
    version: str
    duration: float
    termination: str | None


class Evaluation(BaseModel):
    id: str
    status: str
    error: str | None
    result: Grade | None


class SubmissionView(BaseModel):
    source: str
    hash: str
    elapsed: float
    explanation: str | None
    changed_lines: int
    diff: str
    metadata: dict[str, Any]
    evaluation: Evaluation | None


class RoundView(BaseModel):
    brief: ChallengeDetail
    id: str
    challenge: str
    version: str
    mode: str
    opponent_label: str
    model: str | None
    created: float
    deadline: float
    server_time: float
    state: str
    revision: int
    draft: str
    human_locked: bool
    opponent_status: str
    opponent_error: str | None
    public_evaluation: str | None
    winner: str | None = None
    human: SubmissionView | None = None
    opponent: SubmissionView | None = None


class HistoryItem(BaseModel):
    id: str
    challenge: str
    created: float
    mode: str
    opponent_label: str
    state: str
    winner: str | None
    human_score: int | None
    opponent_score: int | None


class History(BaseModel):
    items: list[HistoryItem]
    total: int
    page: int


class Queued(BaseModel):
    id: str
    status: str
