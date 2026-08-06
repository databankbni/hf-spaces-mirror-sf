from __future__ import annotations

from dataclasses import dataclass

RETRYABLE_STATUS_CODES = frozenset({429, 500, 502, 503, 504})
BACKOFF_SECONDS = (0, 10, 30, 120, 600)


@dataclass(frozen=True, slots=True)
class RetryDecision:
    retryable: bool
    refresh_token_first: bool = False
    delay_seconds: int = 0


def classify_retry(*, status_code: int | None = None, network_error: bool = False, attempt: int = 1) -> RetryDecision:
    delay = BACKOFF_SECONDS[min(max(attempt - 1, 0), len(BACKOFF_SECONDS) - 1)]
    if network_error or status_code in RETRYABLE_STATUS_CODES:
        return RetryDecision(True, delay_seconds=delay)
    if status_code == 401:
        return RetryDecision(attempt <= 1, refresh_token_first=True, delay_seconds=0)
    return RetryDecision(False)
