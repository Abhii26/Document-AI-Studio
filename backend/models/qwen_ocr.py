"""Qwen3.5 (qwen3.5:9b) adapter for handwriting and visual document reading. Verified model facts: multimodal
(vision capability), thinking is ON by default and is switched off with the API parameter `think: false`
(otherwise reasoning consumes the output budget), and the model's default sampling (temperature 1,
presence_penalty 1.5) is unsuitable for verbatim transcription (overridden in core.profiles.build_options).
Note: Ollama may ignore `format` when think is false (ollama#14645), so no JSON mode is used here."""
import time
from models import ollama_client as oc
from models.base import OcrResult, b64, strip_think

ROLE = "handwriting"

def build_prompt(language: str = "auto") -> str:
    p = ("Transcribe all text in this image exactly as written, in reading order. Preserve line breaks. "
         "Do not correct spelling or grammar, do not translate, do not summarise and add no commentary. "
         "If a word, number or symbol is unreadable, write [illegible] instead of guessing. "
         "Output only the transcription.")
    if language and language != "auto":
        p += f" The document language is {language}."
    return p

def build_messages(png: bytes, language: str = "auto") -> list:
    return [{"role": "user", "content": build_prompt(language), "images": [b64(png)]}]

def recognize(model: str, png: bytes, *, options: dict, keep_alive=None, cancel=None, language: str = "auto") -> OcrResult:
    t = time.monotonic()
    r = oc.chat_stream(model, build_messages(png, language), options, think=False, keep_alive=keep_alive, cancel=cancel)
    text = strip_think(r["content"])
    if not text and r["thinking"]:
        raise oc.InferenceFailed("The model produced only reasoning text and no transcription", retryable=False)
    return OcrResult(text=text, model=model, truncated=r["done_reason"] == "length", duration_s=time.monotonic() - t,
                     meta={"eval_count": r["eval_count"], "done_reason": r["done_reason"]})
