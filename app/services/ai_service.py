import json
import logging
from typing import Dict, Optional

from flask import current_app

logger = logging.getLogger(__name__)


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
            import google.generativeai as genai

            genai.configure(api_key=api_key)
            model = genai.GenerativeModel("gemini-1.5-flash")
            response = model.generate_content(prompt)
            text = getattr(response, "text", None) or "I could not generate a response."
            return {"ok": True, "answer": text.strip()}
        except Exception as exc:
            logger.exception("Gemini request failed")
            return {"ok": False, "error": f"AI service error: {exc}"}
