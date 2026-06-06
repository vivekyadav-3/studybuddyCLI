"""Quiz data model and interactive terminal runner.

Design notes:
- `QuizQuestion` is a @dataclass matching the AI client's JSON schema exactly.
- `QuizResult` carries the final score for display and storage.
- `QuizRunner.run()` drives the full interactive loop using only Rich +
  standard `input()` — no external readline dependency needed.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from rich.console import Console
from rich.panel import Panel
from rich.text import Text
from rich import box

console = Console()

# ---------------------------------------------------------------------------
# Data Models
# ---------------------------------------------------------------------------

@dataclass
class QuizQuestion:
    """A single multiple-choice quiz question."""

    question: str
    options: list[str]   # ["A. ...", "B. ...", "C. ...", "D. ..."]
    correct: str         # "A", "B", "C", or "D"
    explanation: str

    @classmethod
    def from_dict(cls, data: dict) -> "QuizQuestion":
        return cls(
            question=data["question"],
            options=data["options"],
            correct=data["correct"].strip().upper(),
            explanation=data["explanation"],
        )


@dataclass
class QuizResult:
    """Holds the outcome of a completed quiz session."""

    topic: str
    score: int
    total: int

    @property
    def percentage(self) -> float:
        return (self.score / self.total * 100) if self.total else 0.0

    @property
    def grade(self) -> str:
        pct = self.percentage
        if pct >= 90:
            return "A+"
        elif pct >= 80:
            return "A"
        elif pct >= 70:
            return "B"
        elif pct >= 60:
            return "C"
        else:
            return "F"

    @property
    def emoji(self) -> str:
        pct = self.percentage
        if pct >= 80:
            return "[Trophy]"
        elif pct >= 60:
            return "[Good]"
        else:
            return "[Study]"


# ---------------------------------------------------------------------------
# Runner
# ---------------------------------------------------------------------------

_VALID_ANSWERS = {"a", "b", "c", "d"}


class QuizRunner:
    """Drives the interactive terminal quiz loop."""

    def run(self, questions: list[QuizQuestion], topic: str) -> QuizResult:
        """Run through all questions interactively.

        Args:
            questions: List of :class:`QuizQuestion` instances.
            topic: Topic label displayed in the UI.

        Returns:
            A :class:`QuizResult` with the final score.
        """
        total = len(questions)
        score = 0

        console.print()
        console.rule(f"[bold cyan]Quiz: {topic}[/bold cyan]")
        console.print(f"[dim]  {total} questions  |  type a/b/c/d and press Enter[/dim]")
        console.print()

        for idx, q in enumerate(questions, start=1):
            score += self._ask_question(q, idx, total)

        result = QuizResult(topic=topic, score=score, total=total)
        self._show_result(result)
        return result

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _ask_question(q: QuizQuestion, idx: int, total: int) -> int:
        """Display one question, collect input, show feedback.

        Returns:
            1 if answered correctly, 0 otherwise.
        """
        import re

        # Build question panel content
        lines = [f"[bold white]{q.question}[/bold white]\n"]
        for i, opt in enumerate(q.options):
            letter = chr(65 + i)  # "A", "B", "C", "D"
            clean_opt = re.sub(r"^[A-D][\.\)]\s*", "", opt, flags=re.IGNORECASE)
            lines.append(f"  [cyan]{letter}[/cyan]. {clean_opt}")

        body = "\n".join(lines)

        console.print(
            Panel(
                body,
                title=f"[bold yellow]QUESTION {idx} / {total}[/bold yellow]",
                border_style="blue",
                box=box.ROUNDED,
                padding=(1, 2),
            )
        )

        # Collect valid answer
        while True:
            raw = console.input("[bold]Your answer [cyan][a/b/c/d][/cyan]:[/bold] ").strip().lower()
            if raw in _VALID_ANSWERS:
                break
            console.print("[red]  ↳ Please enter a, b, c, or d.[/red]")

        user_letter = raw.upper()
        correct = q.correct.upper()
        is_correct = user_letter == correct

        if is_correct:
            console.print(f"\n[bold green]  CORRECT![/bold green]")
        else:
            correct_idx = ord(correct) - 65
            if 0 <= correct_idx < len(q.options):
                correct_opt = q.options[correct_idx]
            else:
                correct_opt = correct
            console.print(
                f"\n[bold red]  WRONG! The correct answer is [cyan]{correct_opt}[/cyan][/bold red]"
            )

        console.print(f"[dim]  Explanation: {q.explanation}[/dim]")
        console.print()

        return 1 if is_correct else 0

    @staticmethod
    def _show_result(result: QuizResult) -> None:
        """Display the final score panel."""
        pct = result.percentage
        color = "green" if pct >= 70 else "yellow" if pct >= 50 else "red"

        summary = (
            f"[bold {color}]{result.emoji}  {result.score} / {result.total} correct[/bold {color}]\n"
            f"[bold white]Score: {pct:.1f}%  |  Grade: {result.grade}[/bold white]"
        )

        console.print(
            Panel(
                summary,
                title=f"[bold]Quiz Complete -- {result.topic}[/bold]",
                border_style=color,
                box=box.DOUBLE,
                padding=(1, 4),
            )
        )
        console.print()
