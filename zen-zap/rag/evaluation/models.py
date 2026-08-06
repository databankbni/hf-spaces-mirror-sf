from dataclasses import dataclass


# Evaluation
# -----------------------------
@dataclass(slots=True)
class EvaluationQuestion:
    id: int
    question: str
    document: str


@dataclass(slots=True)
class EvaluationResult:
    question_id: int
    expected_document: str
    retrieved_documents: list[str]
    latency_ms: float
