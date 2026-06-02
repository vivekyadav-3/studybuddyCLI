"""Flashcard data model and manager.

Design notes:
- `Flashcard` is a plain @dataclass for clarity and easy JSON serialisation.
- UUIDs make each card uniquely addressable for the mark-known feature.
- `FlashcardManager` is a thin factory that delegates AI calls to `ai_client`
  and wraps raw dicts into typed `Flashcard` objects.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from studybuddy import ai_client


# ---------------------------------------------------------------------------
# Data Model
# ---------------------------------------------------------------------------

@dataclass
class Flashcard:
    """A single flashcard with question, answer, and review metadata."""

    question: str
    answer: str
    topic: str
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    created_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    known: bool = False

    def to_dict(self) -> dict:
        """Serialise to a plain dict (for JSON storage)."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Flashcard":
        """Deserialise from a dict loaded from JSON storage."""
        return cls(
            question=data["question"],
            answer=data["answer"],
            topic=data.get("topic", "Unknown"),
            id=data.get("id", str(uuid.uuid4())),
            created_at=data.get("created_at", datetime.now(timezone.utc).isoformat()),
            known=data.get("known", False),
        )


# ---------------------------------------------------------------------------
# Manager
# ---------------------------------------------------------------------------

class FlashcardManager:
    """Factory for creating Flashcard objects from various sources."""

    @staticmethod
    def from_topic(topic: str, cards_data: list[dict]) -> list[Flashcard]:
        """Wrap a list of raw AI response dicts into Flashcard objects.

        Args:
            topic: The topic string (stored on each card).
            cards_data: List of ``{"question": ..., "answer": ...}`` dicts
                        returned by :func:`ai_client.generate_flashcards`.

        Returns:
            List of :class:`Flashcard` instances.
        """
        return [
            Flashcard(
                question=item["question"],
                answer=item["answer"],
                topic=topic,
            )
            for item in cards_data
        ]

    @staticmethod
    def from_file(path: str | Path, count: int = 10) -> tuple[list[Flashcard], str]:
        """Read a text/markdown file and generate flashcards from its content.

        Args:
            path: Path to a ``.txt`` or ``.md`` file.
            count: Number of flashcards to generate.

        Returns:
            A tuple of ``(list[Flashcard], topic_label)`` where *topic_label*
            is derived from the filename.

        Raises:
            FileNotFoundError: If the file does not exist.
            ValueError: If the file is empty.
        """
        file_path = Path(path)
        if not file_path.exists():
            raise FileNotFoundError(f"File not found: {path}")

        text = file_path.read_text(encoding="utf-8").strip()
        if not text:
            raise ValueError(f"File is empty: {path}")

        topic_label = file_path.stem.replace("_", " ").replace("-", " ").title()
        cards_data = ai_client.generate_flashcards_from_text(text, count=count)
        cards = [
            Flashcard(
                question=item["question"],
                answer=item["answer"],
                topic=topic_label,
            )
            for item in cards_data
        ]
        return cards, topic_label
