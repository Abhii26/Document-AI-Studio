import base64, re
from dataclasses import dataclass, field

@dataclass
class OcrResult:
    text: str
    model: str
    truncated: bool = False
    duration_s: float = 0.0
    meta: dict = field(default_factory=dict)

def b64(png: bytes) -> str:
    return base64.b64encode(png).decode("ascii")

_THINK = re.compile(r"<think>.*?</think>", re.S)

def strip_think(text: str) -> str:
    return _THINK.sub("", text).strip()
