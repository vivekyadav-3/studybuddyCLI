"""NVIDIA NIM API client — handles all AI calls for StudyBuddy.

Key design decisions:
- Uses the `openai` SDK with a custom base_url for NVIDIA NIM compatibility.
- All prompts explicitly instruct the model to return ONLY valid JSON arrays
  to make parsing robust.  We use a fallback regex extractor if the model
  wraps the JSON in markdown code fences.
- Custom exception hierarchy so callers can distinguish network vs parsing failures.
"""

from __future__ import annotations

import json
import re
import textwrap
from typing import Any

from openai import OpenAI, APIConnectionError, AuthenticationError, RateLimitError
from rich.console import Console

from studybuddy.config import Config

console = Console()


# ---------------------------------------------------------------------------
# Custom Exceptions
# ---------------------------------------------------------------------------

class APIError(Exception):
    """Raised when the NVIDIA NIM API call itself fails (network, auth, rate limit)."""


class InvalidResponseError(Exception):
    """Raised when the API returns a response that cannot be parsed as expected JSON."""


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_JSON_ARRAY_RE = re.compile(r"\[.*?\]", re.DOTALL)
_JSON_OBJECT_RE = re.compile(r"\{.*?\}", re.DOTALL)


def _extract_json(text: str) -> Any:
    """Extract the first valid JSON array or object from a string.

    The model sometimes wraps JSON in markdown fences (```json ... ```) or
    adds preamble text.  This strips those and returns the parsed value.

    Raises:
        InvalidResponseError: if no valid JSON can be found.
    """
    # Strip markdown fences if present
    text = re.sub(r"```(?:json)?", "", text).strip()

    # Try full parse first (clean response)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    # Try to find a JSON array
    match = _JSON_ARRAY_RE.search(text)
    if match:
        try:
            return json.loads(match.group())
        except json.JSONDecodeError:
            pass

    raise InvalidResponseError(
        f"Could not extract valid JSON from model response.\nRaw response:\n{text[:500]}"
    )


def _chat(messages: list[dict], **kwargs: Any) -> str:
    """Low-level chat completion call.  Returns the assistant message text.

    Args:
        messages: OpenAI-style message list.
        **kwargs: Extra parameters forwarded to `client.chat.completions.create`.

    Raises:
        APIError: On network / auth / rate-limit failures.
    """
    Config.validate()
    client = OpenAI(api_key=Config.API_KEY, base_url=Config.BASE_URL)

    try:
        response = client.chat.completions.create(
            model=Config.MODEL,
            messages=messages,  # type: ignore[arg-type]
            temperature=0.7,
            max_tokens=4096,
            **kwargs,
        )
        return response.choices[0].message.content or ""
    except AuthenticationError as exc:
        raise APIError(
            "Authentication failed. Check your NVIDIA API key with [cyan]studybuddy --configure[/cyan]."
        ) from exc
    except RateLimitError as exc:
        raise APIError("Rate limit exceeded. Please wait a moment and try again.") from exc
    except APIConnectionError as exc:
        raise APIError(f"Could not connect to NVIDIA NIM API: {exc}") from exc


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def generate_flashcards(topic: str, count: int = 10) -> list[dict]:
    """Ask the model to generate *count* flashcards on *topic*.

    Returns:
        A list of dicts, each with keys ``"question"`` and ``"answer"``.

    Raises:
        APIError: On network/auth failures.
        InvalidResponseError: If the model doesn't return parseable JSON.
    """
    system_prompt = textwrap.dedent("""\
        You are an expert tutor and flashcard creator.
        Your ONLY job is to output valid JSON — nothing else.
        Do NOT add any explanation, preamble, or markdown formatting.
        Output ONLY a raw JSON array with no surrounding text.
    """)

    user_prompt = textwrap.dedent(f"""\
        Generate exactly {count} flashcards about: "{topic}"

        Return ONLY a valid JSON array in this exact format:
        [
          {{"question": "...", "answer": "..."}},
          {{"question": "...", "answer": "..."}}
        ]

        Rules:
        - Each question should test one specific concept.
        - Answers should be clear and concise (2-4 sentences max).
        - Cover a variety of subtopics within "{topic}".
        - Output ONLY the JSON array, no extra text.
    """)

    raw = _chat([
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ])

    data = _extract_json(raw)

    if not isinstance(data, list):
        raise InvalidResponseError("Expected a JSON array of flashcards.")

    # Validate + normalise each card
    cards: list[dict] = []
    for item in data:
        if isinstance(item, dict) and "question" in item and "answer" in item:
            cards.append({"question": str(item["question"]), "answer": str(item["answer"])})

    if not cards:
        raise InvalidResponseError("Model returned an empty or malformed flashcard list.")

    return cards[:count]  # Trim if model returns more than requested


def generate_flashcards_from_text(text: str, count: int = 10) -> list[dict]:
    """Generate flashcards from an arbitrary block of text (e.g. notes file).

    Returns same format as :func:`generate_flashcards`.
    """
    # Truncate very long texts to avoid token overflow
    max_chars = 6000
    if len(text) > max_chars:
        text = text[:max_chars] + "\n[... content truncated ...]"

    system_prompt = textwrap.dedent("""\
        You are an expert tutor. Extract the key concepts from the provided text
        and turn them into flashcards. Output ONLY valid JSON — no preamble, no markdown.
    """)

    user_prompt = textwrap.dedent(f"""\
        Based on the following notes, generate exactly {count} flashcards.

        NOTES:
        {text}

        Return ONLY a valid JSON array:
        [
          {{"question": "...", "answer": "..."}},
          ...
        ]

        Output ONLY the JSON array, nothing else.
    """)

    raw = _chat([
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ])

    data = _extract_json(raw)
    if not isinstance(data, list):
        raise InvalidResponseError("Expected a JSON array of flashcards from text.")

    cards: list[dict] = []
    for item in data:
        if isinstance(item, dict) and "question" in item and "answer" in item:
            cards.append({"question": str(item["question"]), "answer": str(item["answer"])})

    if not cards:
        raise InvalidResponseError("Model returned no valid flashcards from the provided text.")

    return cards[:count]


def generate_quiz(topic: str, count: int = 5) -> list[dict]:
    """Generate *count* multiple-choice quiz questions on *topic*.

    Returns:
        A list of dicts, each with keys:
        ``"question"``, ``"options"`` (list of 4 strings like "A. ..."),
        ``"correct"`` ("A"/"B"/"C"/"D"), ``"explanation"``.

    Raises:
        APIError: On network/auth failures.
        InvalidResponseError: If the model doesn't return parseable JSON.
    """
    system_prompt = textwrap.dedent("""\
        You are an expert quiz maker.
        Output ONLY valid JSON — no preamble, no markdown, no extra text.
    """)

    user_prompt = textwrap.dedent(f"""\
        Generate exactly {count} multiple-choice quiz questions about: "{topic}"

        Return ONLY a valid JSON array in this exact format:
        [
          {{
            "question": "What does X do?",
            "options": ["A. First option", "B. Second option", "C. Third option", "D. Fourth option"],
            "correct": "B",
            "explanation": "Because..."
          }}
        ]

        Rules:
        - Each question must have exactly 4 options labelled A, B, C, D.
        - "correct" must be exactly one of: "A", "B", "C", or "D".
        - "explanation" should briefly explain why the correct answer is right.
        - Questions should be clear and unambiguous.
        - Output ONLY the JSON array, no extra text.
    """)

    raw = _chat([
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ])

    data = _extract_json(raw)
    if not isinstance(data, list):
        raise InvalidResponseError("Expected a JSON array of quiz questions.")

    questions: list[dict] = []
    for item in data:
        if not isinstance(item, dict):
            continue
        required = {"question", "options", "correct", "explanation"}
        if not required.issubset(item.keys()):
            continue
        options = item["options"]
        correct = str(item["correct"]).strip().upper()
        if not isinstance(options, list) or len(options) != 4:
            continue
        if correct not in ("A", "B", "C", "D"):
            continue
        questions.append({
            "question": str(item["question"]),
            "options": [str(o) for o in options],
            "correct": correct,
            "explanation": str(item["explanation"]),
        })

    if not questions:
        raise InvalidResponseError("Model returned no valid quiz questions.")

    return questions[:count]


def generate_quiz_from_text(text: str, count: int = 5) -> list[dict]:
    """Generate quiz questions from raw text notes. Same return type as :func:`generate_quiz`."""
    max_chars = 6000
    if len(text) > max_chars:
        text = text[:max_chars] + "\n[... content truncated ...]"

    system_prompt = textwrap.dedent("""\
        You are an expert quiz maker. Read the notes and create quiz questions.
        Output ONLY valid JSON — no preamble, no markdown, no extra text.
    """)

    user_prompt = textwrap.dedent(f"""\
        Based on the following notes, generate exactly {count} multiple-choice quiz questions.

        NOTES:
        {text}

        Return ONLY a valid JSON array:
        [
          {{
            "question": "...",
            "options": ["A. ...", "B. ...", "C. ...", "D. ..."],
            "correct": "A",
            "explanation": "..."
          }}
        ]

        Output ONLY the JSON array, nothing else.
    """)

    raw = _chat([
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ])

    data = _extract_json(raw)
    if not isinstance(data, list):
        raise InvalidResponseError("Expected a JSON array of quiz questions from text.")

    questions: list[dict] = []
    for item in data:
        if not isinstance(item, dict):
            continue
        required = {"question", "options", "correct", "explanation"}
        if not required.issubset(item.keys()):
            continue
        options = item["options"]
        correct = str(item["correct"]).strip().upper()
        if not isinstance(options, list) or len(options) != 4:
            continue
        if correct not in ("A", "B", "C", "D"):
            continue
        questions.append({
            "question": str(item["question"]),
            "options": [str(o) for o in options],
            "correct": correct,
            "explanation": str(item["explanation"]),
        })

    if not questions:
        raise InvalidResponseError("Model returned no valid quiz questions from the provided text.")

    return questions[:count]
