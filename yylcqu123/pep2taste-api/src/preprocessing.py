import re


AA_PATTERN = re.compile(r"^[ACDEFGHIKLMNPQRSTVWY]+$", re.IGNORECASE)


def clean_sequence(sequence: str) -> str:
    sequence = (sequence or "").strip().upper()
    return re.sub(r"\s+", "", sequence)


def validate_sequence(sequence: str, min_len: int = 2, max_len: int = 80) -> tuple[bool, str]:
    sequence = clean_sequence(sequence)
    if not sequence:
        return False, "Sequence is empty."
    if len(sequence) < min_len:
        return False, f"Sequence is too short: {len(sequence)}."
    if len(sequence) > max_len:
        return False, f"Sequence is too long: {len(sequence)}."
    if not AA_PATTERN.match(sequence):
        return False, "Sequence contains non-standard amino acid characters."
    return True, "OK"
