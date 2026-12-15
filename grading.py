"""Pure deterministic comparison; independent of Anki and FSRS."""
from unicodedata import normalize


def normalized(value: str) -> str:
    return normalize('NFC', value).strip()


def is_correct(expected: str, provided: str, ignore_initial_case: bool = True) -> bool:
    a, b = normalized(expected), normalized(provided)
    if not a or not b:
        return False
    if a == b:
        return True
    if not ignore_initial_case or len(a) != len(b):
        return False
    # The initial alphabetic character is the only one whose case may differ.
    i = next((i for i, ch in enumerate(a) if ch.isalpha()), None)
    return (i is not None and b[i].isalpha() and a[:i] == b[:i]
            and a[i+1:] == b[i+1:] and a[i].lower() == b[i].lower())


def rating(expected: str, provided: str, ignore_initial_case: bool = True) -> int:
    return 3 if is_correct(expected, provided, ignore_initial_case) else 1
