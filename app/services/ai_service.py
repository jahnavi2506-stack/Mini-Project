import json
import logging
from typing import Dict, Optional

from flask import current_app

logger = logging.getLogger(__name__)


class AIService:
    @staticmethod
    def _select_model(genai):
        preferred_names = [
            "gemini-3.6-flash",
            "gemini-3.5-flash",
            "gemini-flash-latest",
            "gemini-flash-lite-latest",
            "gemini-3.1-flash-lite",
            "gemini-2.5-flash-lite",
            "gemini-2.5-pro",
            "gemini-1.5-flash",
        ]

        available = []
        try:
            for model in genai.list_models():
                methods = getattr(model, "supported_generation_methods", []) or []
                if "generateContent" not in methods:
                    continue
                name = getattr(model, "name", "") or ""
                if name:
                    available.append(name)
        except Exception:
            available = []

        for preferred in preferred_names:
            full_name = f"models/{preferred}"
            if full_name in available or preferred in available:
                return preferred

        for name in available:
            short_name = name.split("/", 1)[-1]
            if (
                "flash" in short_name
                and "preview" not in short_name
                and "image" not in short_name
                and "tts" not in short_name
            ):
                return short_name

        for name in available:
            short_name = name.split("/", 1)[-1]
            if "preview" not in short_name and "image" not in short_name and "tts" not in short_name:
                return short_name

        for name in available:
            return name.split("/", 1)[-1]

        return "gemini-flash-latest"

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
            model = genai.GenerativeModel(AIService._select_model(genai))
            response = model.generate_content(prompt)
            text = getattr(response, "text", None) or "I could not generate a response."
            return {"ok": True, "answer": text.strip()}
        except Exception as exc:
            logger.exception("Gemini request failed")
            return {"ok": False, "error": f"AI service error: {exc}"}
