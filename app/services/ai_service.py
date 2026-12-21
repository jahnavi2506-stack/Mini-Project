import json
import logging
from typing import Dict

from flask import current_app

logger = logging.getLogger(__name__)

# Verified against this project's Gemini API model list. list_models() is not
# called on each question, because that extra request delays the assistant.
MODEL_NAME = "gemini-3.6-flash"
# google-genai HttpOptions.timeout is in milliseconds.
REQUEST_TIMEOUT_MS = 25_000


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
            response = client.models.generate_content(
                model=MODEL_NAME,
                contents=prompt,
            )
            text = getattr(response, "text", None) or "I could not generate a response."
            return {"ok": True, "answer": text.strip()}
        except Exception as exc:
            detail = str(exc)
            if api_key:
                detail = detail.replace(api_key, "[redacted]")
            logger.error("Gemini request failed: %s", detail)
            return {"ok": False, "error": "AI service error: Gemini request failed."}
