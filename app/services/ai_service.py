import json
import logging
import time
from typing import Dict

from flask import current_app

logger = logging.getLogger(__name__)

# Verified against this project's Gemini API model list. list_models() is not
# called on each question, because that extra request delays the assistant.
# gemini-3.5-flash-lite is a stable Flash-Lite model used after live checks
# showed gemini-3.6-flash returning UNAVAILABLE under high demand.
MODEL_NAME = "gemini-3.5-flash-lite"
# google-genai HttpOptions.timeout is in milliseconds.
REQUEST_TIMEOUT_MS = 25_000
# One retry keeps the worst case near 25s + 1s + 25s, below Gunicorn's 60s timeout.
RETRYABLE_STATUS_CODES = {500, 502, 503, 504}
RETRY_DELAY_SECONDS = 1
GEMINI_FAILURE_MESSAGE = "The AI assistant is temporarily unavailable. Please try again."


def _gemini_status_code(exc: Exception):
    code = getattr(exc, "code", None)
    if isinstance(code, int):
        return code
    status_code = getattr(exc, "status_code", None)
    if isinstance(status_code, int):
        return status_code
    return None


def _is_retryable_gemini_error(exc: Exception) -> bool:
    code = _gemini_status_code(exc)
    if code is not None:
        return code in RETRYABLE_STATUS_CODES

    status = str(getattr(exc, "status", "") or "").upper()
    if status in {"DEADLINE_EXCEEDED", "UNAVAILABLE", "INTERNAL"}:
        return True

    text = str(exc).upper()
    if any(
        marker in text
        for marker in (
            "429",
            "RESOURCE_EXHAUSTED",
            "401",
            "403",
            "UNAUTHENTICATED",
            "PERMISSION_DENIED",
            "INVALID_ARGUMENT",
        )
    ):
        return False
    return any(marker in text for marker in ("504", "503", "502", "DEADLINE_EXCEEDED"))


class AIService:
    @staticmethod
    def answer_question(question: str, context: Dict) -> Dict:
        api_key = current_app.config.get("GEMINI_API_KEY")
        if not api_key:
            return {
                "ok": False,
                "error": "Gemini API is not configured. Set GEMINI_API_KEY in your environment.",
            }

        if not question or len(question.strip()) < 3:
            return {"ok": False, "error": "Please provide a valid question."}

        prompt = (
            "You are IntelliBank Financial AI Assistant. Answer ONLY using the structured "
            "financial context below. If the answer is not supported by the data, say that "
            "the required data is unavailable. Never invent numbers. Never reveal secrets.\n\n"
            f"CONTEXT:\n{json.dumps(context, default=str)}\n\n"
            f"QUESTION:\n{question.strip()}\n"
        )

        try:
            from google import genai
            from google.genai import types

            client = genai.Client(
                api_key=api_key,
                http_options=types.HttpOptions(timeout=REQUEST_TIMEOUT_MS),
            )
            last_exc = None
            for attempt in range(2):
                try:
                    response = client.models.generate_content(
                        model=MODEL_NAME,
                        contents=prompt,
                    )
                    text = getattr(response, "text", None) or "I could not generate a response."
                    return {"ok": True, "answer": text.strip()}
                except Exception as exc:
                    last_exc = exc
                    if attempt == 0 and _is_retryable_gemini_error(exc):
                        detail = str(exc)
                        if api_key:
                            detail = detail.replace(api_key, "[redacted]")
                        logger.warning("Gemini transient failure, retrying once: %s", detail)
                        time.sleep(RETRY_DELAY_SECONDS)
                        continue
                    break

            detail = str(last_exc)
            if api_key:
                detail = detail.replace(api_key, "[redacted]")
            logger.error("Gemini request failed: %s", detail)
            return {"ok": False, "error": GEMINI_FAILURE_MESSAGE}
        except Exception as exc:
            detail = str(exc)
            if api_key:
                detail = detail.replace(api_key, "[redacted]")
            logger.error("Gemini request failed: %s", detail)
            return {"ok": False, "error": GEMINI_FAILURE_MESSAGE}
