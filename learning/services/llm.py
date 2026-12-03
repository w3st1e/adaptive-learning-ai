"""Explain a wrong student answer through the OpenAI Responses API."""

import logging
import os

from openai import OpenAI, OpenAIError

logger = logging.getLogger(__name__)

DEFAULT_MODEL = "gpt-6-luna"
REQUEST_TIMEOUT_SECONDS = 20.0
MAX_OUTPUT_TOKENS = 450
MAX_INPUT_CHARS = 4000
MAX_OUTPUT_CHARS = 2000

INSTRUCTIONS = (
    "Ты объясняешь ученику ошибку в учебном задании. "
    "Пиши по-русски: кратко, спокойно и понятно. "
    "Раздели объяснение на короткие логические шаги и отделяй шаги пустой строкой. "
    "Формулировки должны быть математически корректными. "
    "Не используй LaTeX, Markdown, HTML и символ обратного слеша. "
    "Записывай формулы обычным текстом, например x/2 + x/3 = 5, 5x/6 = 5, x = 6. "
    "Используй только вопрос, выбранный вариант, правильный вариант, уверенность и эталонное объяснение. "
    "Не повторяй фразу об уверенности ученика, если она не помогает понять ошибку. "
    "Не утверждай причину ошибки как установленный факт. "
    "Если указываешь возможную причину, формулируй её как предположение. "
    "Не добавляй новых условий задачи и не меняй правильный ответ. "
    "Если эталонного объяснения нет, коротко покажи, чем выбранный вариант отличается от правильного."
)


class ExplanationUnavailable(Exception):
    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


def api_configured():
    return bool(os.environ.get("OPENAI_API_KEY", "").strip())


def explain_mistake(
    *,
    question_text,
    selected_text,
    correct_text,
    confidence,
    reference_explanation,
):
    api_key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not api_key:
        raise ExplanationUnavailable("missing_key")

    model = os.environ.get("OPENAI_MODEL", "").strip() or DEFAULT_MODEL
    client = OpenAI(
        api_key=api_key,
        timeout=REQUEST_TIMEOUT_SECONDS,
        max_retries=0,
    )
    try:
        response = client.responses.create(
            model=model,
            instructions=INSTRUCTIONS,
            input=_build_input(
                question_text=question_text,
                selected_text=selected_text,
                correct_text=correct_text,
                confidence=confidence,
                reference_explanation=reference_explanation,
            ),
            max_output_tokens=MAX_OUTPUT_TOKENS,
            store=False,
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
    except OpenAIError as exc:
        logger.warning("Explanation request failed (%s)", type(exc).__name__)
        raise ExplanationUnavailable("api") from exc

    text = _clean_output(getattr(response, "output_text", ""))
    if not text:
        raise ExplanationUnavailable("empty")
    return text


def _build_input(
    *,
    question_text,
    selected_text,
    correct_text,
    confidence,
    reference_explanation,
):
    reference = reference_explanation.strip() or "Нет эталонного объяснения в базе."
    return (
        "Разбери ошибку по этим данным.\n\n"
        f"Вопрос:\n{_clip(question_text)}\n\n"
        f"Выбранный вариант:\n{_clip(selected_text)}\n\n"
        f"Правильный вариант:\n{_clip(correct_text)}\n\n"
        f"Уверенность ученика:\n{_clip(confidence)}\n\n"
        f"Эталонное объяснение:\n{_clip(reference)}"
    )


def _clip(value):
    return str(value or "").strip()[:MAX_INPUT_CHARS]


def _clean_output(value):
    if not isinstance(value, str):
        return ""
    cleaned = "".join(
        char for char in value
        if char in "\n\t" or ord(char) >= 32
    )
    return cleaned.strip()[:MAX_OUTPUT_CHARS]
