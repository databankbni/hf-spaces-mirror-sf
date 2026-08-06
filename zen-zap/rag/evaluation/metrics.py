from evaluation.models import EvaluationResult


def recall_at_k(
    results: list[EvaluationResult],
    k: int,
) -> float:
    hits = 0

    for result in results:
        if result.expected_document in result.retrieved_documents[:k]:
            hits += 1

    return hits / len(results)


def mean_reciprocal_rank(
    results: list[EvaluationResult],
) -> float:
    total = 0.0

    for result in results:
        rank = 0

        for i, document in enumerate(result.retrieved_documents, start=1):
            if document == result.expected_document:
                rank = i
                break

        if rank:
            total += 1 / rank

    return total / len(results)


def average_latency(
    results: list[EvaluationResult],
) -> float:
    return sum(r.latency_ms for r in results) / len(results)
