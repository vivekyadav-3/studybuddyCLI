# -*- coding: utf-8 -*-
"""StudyBuddy CLI - main command entry-point.

All user-facing commands are defined here using Typer + Rich.
The module is intentionally the *only* place that imports Typer; all other
modules are pure Python / Rich so they stay testable in isolation.

NOTE: We force UTF-8 stdout/stderr at import time so emoji render correctly
on Windows regardless of the terminal's default codepage.

Command summary
---------------
  studybuddy "topic"                    -> generate & display flashcards
  studybuddy "topic" --quiz             -> interactive quiz
  studybuddy "topic" --count N          -> set card / question count
  studybuddy --file notes.txt           -> flashcards from file
  studybuddy --file notes.txt --quiz    -> quiz from file
  studybuddy --review                   -> review all saved flashcards
  studybuddy --review "Python"          -> review by topic
  studybuddy --history                  -> show quiz score history
  studybuddy --clear                    -> clear saved flashcards
  studybuddy --configure                -> API key setup wizard
"""

from __future__ import annotations

import io
import sys
from pathlib import Path

# Force UTF-8 so rich characters render correctly on Windows cp1252 terminals
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

from typing import Optional


import typer
from rich import box
from rich.columns import Columns
from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.table import Table
from rich.text import Text

from studybuddy import __version__
from studybuddy.config import Config, ConfigError, run_configure_wizard
from studybuddy.ai_client import (
    APIError,
    InvalidResponseError,
    generate_flashcards,
    generate_flashcards_from_text,
    generate_quiz,
    generate_quiz_from_text,
)
from studybuddy.flashcard import Flashcard, FlashcardManager
from studybuddy.quiz import QuizQuestion, QuizRunner
from studybuddy.storage import StorageManager

# ---------------------------------------------------------------------------
# App setup
# ---------------------------------------------------------------------------

app = typer.Typer(
    name="studybuddy",
    help="📚 AI-powered flashcards and quizzes in your terminal.",
    add_completion=False,
    rich_markup_mode="rich",
    no_args_is_help=False,
)
console = Console()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _abort(message: str) -> None:
    """Print an error and exit with code 1."""
    console.print(f"\n[bold red]Error:[/bold red] {message}\n")
    raise typer.Exit(1)


def _print_header() -> None:
    """Print a splash banner on startup."""
    console.print(
        Panel(
            "[bold cyan]StudyBuddy[/bold cyan]  [dim]v{v}[/dim]\n"
            "[dim]AI-powered flashcards & quizzes  |  Powered by NVIDIA NIM[/dim]".format(v=__version__),
            border_style="cyan",
            box=box.ROUNDED,
            expand=False,
        )
    )
    console.print()


# ---------------------------------------------------------------------------
# Flashcard display
# ---------------------------------------------------------------------------

def _display_flashcards(cards: list[Flashcard], topic: str) -> None:
    """Interactive card-flip viewer with keyboard navigation."""
    if not cards:
        console.print("[yellow]No flashcards to display.[/yellow]")
        return

    console.print()
    console.rule(f"[bold cyan]Flashcards: {topic}[/bold cyan]")
    console.print(
        "[dim]Controls: [Enter] flip  [n] next  [p] prev  [k] mark known  [q] quit[/dim]\n"
    )

    idx = 0
    total = len(cards)
    showing_answer = False

    while True:
        card = cards[idx]
        known_badge = " [green]✓ Known[/green]" if card.known else ""

        # Question side
        if not showing_answer:
            content = f"[bold white]{card.question}[/bold white]"
            hint = "\n[dim]  Press [bold][Enter][/bold] to reveal answer ▼[/dim]"
            panel = Panel(
                content + hint,
                title=f"[yellow]CARD {idx + 1} / {total}[/yellow]  [dim]|[/dim]  "
                      f"[cyan]{card.topic}[/cyan]{known_badge}",
                border_style="blue",
                box=box.ROUNDED,
                padding=(1, 3),
            )
        else:
            # Answer side
            content = f"[bold green]{card.answer}[/bold green]"
            panel = Panel(
                content,
                title=f"[yellow]CARD {idx + 1} / {total}[/yellow]  [dim]|[/dim]  "
                      f"[cyan]{card.topic}[/cyan]{known_badge}  [green]▲ Answer[/green]",
                border_style="green",
                box=box.ROUNDED,
                padding=(1, 3),
            )

        console.print(panel)

        nav_hint = (
            f"[dim]  [[bold]n[/bold]] Next  "
            f"[[bold]p[/bold]] Prev  "
            f"[[bold]k[/bold]] Mark Known  "
            f"[[bold]q[/bold]] Quit  "
            f"[[bold]Enter[/bold]] {'Flip back' if showing_answer else 'Flip'}[/dim]"
        )
        console.print(nav_hint)

        try:
            key = console.input("").strip().lower()
        except (EOFError, KeyboardInterrupt):
            break

        if key == "" or key == " ":
            showing_answer = not showing_answer
        elif key == "n":
            idx = (idx + 1) % total
            showing_answer = False
        elif key == "p":
            idx = (idx - 1) % total
            showing_answer = False
        elif key == "k":
            card.known = not card.known
            StorageManager.mark_known(card.id, card.known)
            status = "[green]✓ Known[/green]" if card.known else "[dim]Not Known[/dim]"
            console.print(f"  Marked: {status}")
        elif key == "q":
            break
        else:
            console.print("[dim]  Unknown key. Use n/p/k/q or Enter.[/dim]")

    console.print()
    console.print("[dim]Exiting flashcard viewer.[/dim]")


# ---------------------------------------------------------------------------
# Review mode
# ---------------------------------------------------------------------------

def _run_review(topic: Optional[str]) -> None:
    """Load and display saved flashcards, optionally filtered by topic."""
    cards = StorageManager.load_flashcards(topic=topic)

    if not cards:
        if topic:
            console.print(f"[yellow]No saved flashcards found for topic: [cyan]{topic}[/cyan][/yellow]")
        else:
            console.print("[yellow]No saved flashcards yet. Generate some first![/yellow]")
            console.print("[dim]  Example: studybuddy \"Python decorators\"[/dim]")
        return

    label = f"Saved cards{f' — {topic}' if topic else ''}"
    total = len(cards)
    known = sum(1 for c in cards if c.known)

    console.print(
        Panel(
            f"[bold]{total} saved cards[/bold]  |  "
            f"[green]{known} known[/green]  |  "
            f"[red]{total - known} to review[/red]",
            title="[cyan]Review Mode[/cyan]",
            border_style="cyan",
            box=box.ROUNDED,
        )
    )

    # Show unknown (retry) cards first
    cards.sort(key=lambda c: c.known)
    _display_flashcards(cards, label)


# ---------------------------------------------------------------------------
# History display
# ---------------------------------------------------------------------------

def _run_history() -> None:
    """Display quiz score history as a Rich table."""
    history = StorageManager.load_history()

    if not history:
        console.print("[yellow]No quiz history yet. Run a quiz first![/yellow]")
        console.print("[dim]  Example: studybuddy \"Python\" --quiz[/dim]")
        return

    table = Table(
        title="Quiz History",
        box=box.ROUNDED,
        border_style="cyan",
        header_style="bold cyan",
        show_lines=True,
    )
    table.add_column("#", style="dim", width=4, justify="right")
    table.add_column("Topic", style="bold white", min_width=20)
    table.add_column("Score", justify="center", min_width=10)
    table.add_column("%", justify="center", min_width=7)
    table.add_column("Grade", justify="center", min_width=6)
    table.add_column("Date", style="dim", min_width=12)

    for i, entry in enumerate(history, start=1):
        pct = entry.get("percentage", 0.0)
        score = entry.get("score", 0)
        total = entry.get("total", 0)
        topic = entry.get("topic", "Unknown")
        ts = entry.get("timestamp", "")

        # Grade
        if pct >= 90:
            grade = "[bold green]A+[/bold green]"
        elif pct >= 80:
            grade = "[green]A[/green]"
        elif pct >= 70:
            grade = "[cyan]B[/cyan]"
        elif pct >= 60:
            grade = "[yellow]C[/yellow]"
        else:
            grade = "[red]F[/red]"

        # Pct colour
        pct_color = "green" if pct >= 70 else "yellow" if pct >= 50 else "red"
        pct_cell = f"[{pct_color}]{pct:.1f}%[/{pct_color}]"

        # Format date
        try:
            from datetime import datetime
            dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
            date_str = dt.strftime("%Y-%m-%d")
        except (ValueError, AttributeError):
            date_str = ts[:10] if ts else "—"

        table.add_row(
            str(i),
            topic,
            f"{score}/{total}",
            pct_cell,
            grade,
            date_str,
        )

    console.print(table)
    console.print()


# ---------------------------------------------------------------------------
# Main command
# ---------------------------------------------------------------------------

@app.command()
def main(
    topic: Optional[str] = typer.Argument(
        None,
        help="Topic to generate flashcards or quiz questions about.",
    ),
    file: Optional[Path] = typer.Option(
        None, "--file", "-f",
        help="Path to a .txt or .md file to use as the study material.",
        exists=False,   # We validate manually for a nicer error message
    ),
    quiz: bool = typer.Option(
        False, "--quiz", "-q",
        help="Run an interactive multiple-choice quiz instead of flashcards.",
    ),
    count: int = typer.Option(
        10, "--count", "-n",
        help="Number of flashcards or quiz questions to generate.",
        min=1,
        max=30,
    ),
    review: Optional[str] = typer.Option(
        None, "--review", "-r",
        help='Review saved flashcards. Optionally filter by topic, e.g. --review "Python".',
    ),
    review_all: bool = typer.Option(
        False, "--review-all",
        help="Review ALL saved flashcards (no topic filter).",
    ),
    history: bool = typer.Option(
        False, "--history", "-H",
        help="Show quiz score history.",
    ),
    clear: bool = typer.Option(
        False, "--clear",
        help="Clear saved flashcards (all or filtered by --review topic).",
    ),
    configure: bool = typer.Option(
        False, "--configure", "-c",
        help="Run the API key setup wizard.",
    ),
    version: bool = typer.Option(
        False, "--version", "-v",
        help="Show version and exit.",
    ),
    save: bool = typer.Option(
        True, "--save/--no-save",
        help="Save generated flashcards for later review (default: on).",
    ),
) -> None:
    """StudyBuddy — AI-powered flashcards and quizzes in your terminal.

    \b
    Examples:
      studybuddy "Python decorators"
      studybuddy "System Design" --quiz --count 5
      studybuddy --file notes.txt
      studybuddy --review "Python"
      studybuddy --history
      studybuddy --configure
    """
    # --version
    if version:
        console.print(f"StudyBuddy v{__version__}")
        raise typer.Exit()

    # --configure
    if configure:
        _print_header()
        run_configure_wizard()
        raise typer.Exit()

    # --history
    if history:
        _print_header()
        _run_history()
        raise typer.Exit()

    # --clear
    if clear:
        _print_header()
        topic_filter = review if review else None
        removed = StorageManager.clear_cards(topic=topic_filter)
        if topic_filter:
            console.print(f"[green]Cleared {removed} flashcard(s) for topic: [cyan]{topic_filter}[/cyan][/green]")
        else:
            console.print(f"[green]Cleared all {removed} saved flashcard(s).[/green]")
        raise typer.Exit()

    # --review / --review-all
    if review is not None or review_all:
        _print_header()
        topic_filter = review if review else None
        _run_review(topic_filter)
        raise typer.Exit()

    # ---- Generation modes ----

    _print_header()

    # Validate: need either topic or --file
    if not topic and not file:
        console.print(
            Panel(
                "[bold]How to use StudyBuddy:[/bold]\n\n"
                "  [cyan]studybuddy \"Python decorators\"[/cyan]\n"
                "  [cyan]studybuddy \"System Design\" --quiz[/cyan]\n"
                "  [cyan]studybuddy --file notes.txt[/cyan]\n"
                "  [cyan]studybuddy --file notes.txt --quiz[/cyan]\n"
                "  [cyan]studybuddy --review[/cyan]\n"
                "  [cyan]studybuddy --history[/cyan]\n"
                "  [cyan]studybuddy --configure[/cyan]\n",
                title="[bold]Usage[/bold]",
                border_style="dim",
                box=box.ROUNDED,
            )
        )
        raise typer.Exit()

    # Validate API key before making any calls
    try:
        Config.validate()
    except ConfigError as exc:
        _abort(str(exc))

    # ---- Quiz mode from FILE ----
    if file and quiz:
        fpath = Path(file)
        if not fpath.exists():
            _abort(f"File not found: {file}")

        topic_label = fpath.stem.replace("_", " ").replace("-", " ").title()
        text = fpath.read_text(encoding="utf-8").strip()
        if not text:
            _abort(f"File is empty: {file}")

        with Progress(
            SpinnerColumn(),
            TextColumn("[cyan]Generating quiz from {task.description}…"),
            transient=True,
        ) as progress:
            progress.add_task(fpath.name)
            try:
                raw_questions = generate_quiz_from_text(text, count=count)
            except (APIError, InvalidResponseError) as exc:
                _abort(str(exc))

        questions = [QuizQuestion.from_dict(q) for q in raw_questions]
        runner = QuizRunner()
        result = runner.run(questions, topic_label)
        StorageManager.save_quiz_result(topic_label, result.score, result.total)
        raise typer.Exit()

    # ---- Quiz mode from TOPIC ----
    if topic and quiz:
        with Progress(
            SpinnerColumn(),
            TextColumn(f"[cyan]Generating {count}-question quiz on {{task.description}}…"),
            transient=True,
        ) as progress:
            progress.add_task(topic)
            try:
                raw_questions = generate_quiz(topic, count=count)
            except (APIError, InvalidResponseError) as exc:
                _abort(str(exc))

        questions = [QuizQuestion.from_dict(q) for q in raw_questions]
        runner = QuizRunner()
        result = runner.run(questions, topic)
        StorageManager.save_quiz_result(topic, result.score, result.total)
        raise typer.Exit()

    # ---- Flashcard mode from FILE ----
    if file:
        fpath = Path(file)
        if not fpath.exists():
            _abort(f"File not found: {file}")

        with Progress(
            SpinnerColumn(),
            TextColumn("[cyan]Reading file and generating flashcards…"),
            transient=True,
        ) as progress:
            progress.add_task("file")
            try:
                cards, topic_label = FlashcardManager.from_file(fpath, count=count)
            except (FileNotFoundError, ValueError) as exc:
                _abort(str(exc))
            except (APIError, InvalidResponseError) as exc:
                _abort(str(exc))

        if save:
            StorageManager.save_flashcards(cards)
            console.print(f"[dim]  {len(cards)} cards saved for review.[/dim]")

        _display_flashcards(cards, topic_label)
        raise typer.Exit()

    # ---- Flashcard mode from TOPIC ----
    if topic:
        with Progress(
            SpinnerColumn(),
            TextColumn(f"[cyan]Generating {count} flashcards on {{task.description}}…"),
            transient=True,
        ) as progress:
            progress.add_task(topic)
            try:
                raw_cards = generate_flashcards(topic, count=count)
            except (APIError, InvalidResponseError) as exc:
                _abort(str(exc))

        cards = FlashcardManager.from_topic(topic, raw_cards)

        if save:
            StorageManager.save_flashcards(cards)
            console.print(f"[dim]  {len(cards)} cards saved for review.[/dim]")

        _display_flashcards(cards, topic)
        raise typer.Exit()
