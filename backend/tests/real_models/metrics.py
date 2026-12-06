"""Character / word error rates (Levenshtein). Used to MEASURE recognition accuracy against known ground truth."""
import re

def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()

def edit_distance(a, b) -> int:
    prev = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        cur = [i]
        for j, y in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (x != y)))
        prev = cur
    return prev[-1]

def cer(ref: str, hyp: str) -> float:
    r, h = _norm(ref), _norm(hyp)
    return edit_distance(r, h) / max(1, len(r))

def wer(ref: str, hyp: str) -> float:
    r, h = _norm(ref).split(), _norm(hyp).split()
    return edit_distance(r, h) / max(1, len(r))
