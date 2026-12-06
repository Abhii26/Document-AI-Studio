"""GLM-OCR (glm-ocr:latest) adapter. Verified against the model's documentation: it is a 0.9B OCR model that is
'prompt limited': it accepts only the fixed task prompts 'Text Recognition:', 'Formula Recognition:' and
'Table Recognition:' together with an image, and is not a thinking model. Therefore: no system prompt, no free-form
instructions, and NO `think` parameter is sent."""
import time
from models import ollama_client as oc
from models.base import OcrResult, b64

ROLE = "document_ocr"
PROMPT = "Text Recognition:"

def build_messages(png: bytes) -> list:
    return [{"role": "user", "content": PROMPT, "images": [b64(png)]}]

def recognize(model: str, png: bytes, *, options: dict, keep_alive=None, cancel=None, language: str = "auto") -> OcrResult:
    t = time.monotonic()
    r = oc.chat_stream(model, build_messages(png), options, think=None, keep_alive=keep_alive, cancel=cancel)
    return OcrResult(text=r["content"].strip(), model=model, truncated=r["done_reason"] == "length",
                     duration_s=time.monotonic() - t, meta={"eval_count": r["eval_count"], "done_reason": r["done_reason"]})
