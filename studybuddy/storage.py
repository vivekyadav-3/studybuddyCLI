"""Persistent storage for StudyBuddy flashcards and quiz history.

Files are stored in the user's home directory:
  - ~/.studybuddy_cards.json    — all saved flashcards (list of Flashcard dicts)
  - ~/.studybuddy_history.json  — quiz result history (list of result dicts)

Uses `pathlib.Path` for cross-platform compatibility (Windows + macOS/Linux).
File locking is not implemented (single-user CLI tool, not a concern here).
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from studybuddy.flashcard import Flashcard

# ---------------------------------------------------------------------------
# File paths
# ---------------------------------------------------------------------------

_HOME = Path.home()
_CARDS_FILE = _HOME / ".studybuddy_cards.json"
_HISTORY_FILE = _HOME / ".studybuddy_history.json"


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _read_json(path: Path) -> list:
    """Read a JSON array from *path*.  Returns [] if missing or corrupted."""
    if not path.exists():
        return []
    try:
        text = path.read_text(encoding="utf-8").strip()
        if not text:
            return []
        data = json.loads(text)
        return data if isinstance(data, list) else []
    except (json.JSONDecodeError, OSError):
        return []


def _write_json(path: Path, data: list) -> None:
    """Write *data* as a pretty-printed JSON array to *path*."""
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


# ---------------------------------------------------------------------------
# StorageManager
# ---------------------------------------------------------------------------

class StorageManager:
    """High-level read/write API for flashcards and quiz history."""

    # ---- Flashcards -------------------------------------------------------

    @staticmethod
    def save_flashcards(cards: list[Flashcard]) -> None:
        """Append *cards* to the persistent cards file.

        Existing cards with the same ``id`` are updated (idempotent).
        """
        existing: dict[str, dict] = {
            c["id"]: c for c in _read_json(_CARDS_FILE) if "id" in c
        }
        for card in cards:
            d = card.to_dict()
            existing[d["id"]] = d
        _write_json(_CARDS_FILE, list(existing.values()))

    @staticmethod
    def load_flashcards(topic: Optional[str] = None) -> list[Flashcard]:
        """Load saved flashcards, optionally filtered by *topic* (case-insensitive).

        Args:
            topic: If given, only return cards whose ``topic`` contains this string.

        Returns:
            List of :class:`Flashcard` instances.
        """
        raw = _read_json(_CARDS_FILE)
        cards = []
        for item in raw:
            try:
                card = Flashcard.from_dict(item)
                if topic is None or topic.lower() in card.topic.lower():
                    cards.append(card)
            except (KeyError, TypeError):
                continue
        return cards

    @staticmethod
    def mark_known(card_id: str, known: bool = True) -> bool:
        """Toggle the *known* flag for a card identified by *card_id*.

        Returns:
            True if the card was found and updated, False otherwise.
        """
        raw = _read_json(_CARDS_FILE)
        found = False
        for item in raw:
            if item.get("id") == card_id:
                item["known"] = known
                found = True
                break
        if found:
            _write_json(_CARDS_FILE, raw)
        return found

    @staticmethod
    def clear_cards(topic: Optional[str] = None) -> int:
        """Delete saved flashcards.

        Args:
            topic: If given, delete only cards whose topic contains this string.
                   If None, delete all cards.

        Returns:
            Number of cards deleted.
        """
        raw = _read_json(_CARDS_FILE)
        if topic is None:
            _write_json(_CARDS_FILE, [])
            return len(raw)

        kept = []
        removed = 0
        for item in raw:
            if topic.lower() in item.get("topic", "").lower():
                removed += 1
            else:
                kept.append(item)

        _write_json(_CARDS_FILE, kept)
        return removed

    # ---- Quiz History -----------------------------------------------------

    @staticmethod
    def save_quiz_result(topic: str, score: int, total: int) -> None:
        """Append a quiz result to the history file."""
        history = _read_json(_HISTORY_FILE)
        history.append({
            "topic": topic,
            "score": score,
            "total": total,
            "percentage": round(score / total * 100, 1) if total else 0.0,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })
        _write_json(_HISTORY_FILE, history)

    @staticmethod
    def load_history() -> list[dict]:
        """Return all quiz history entries (newest-first)."""
        return list(reversed(_read_json(_HISTORY_FILE)))

    @staticmethod
    def clear_history() -> int:
        """Delete all quiz history.  Returns the number of entries removed."""
        count = len(_read_json(_HISTORY_FILE))
        _write_json(_HISTORY_FILE, [])
        return count
