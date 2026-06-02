"""Configuration management for StudyBuddy CLI."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv
from rich.console import Console
from rich.prompt import Prompt

console = Console()

# Paths where we look for the API key
_ENV_FILE = Path.home() / ".studybuddy.env"
_LOCAL_ENV = Path(".env")


def _load_env() -> None:
    """Load environment variables from known .env locations."""
    if _LOCAL_ENV.exists():
        load_dotenv(_LOCAL_ENV, override=True)
    if _ENV_FILE.exists():
        load_dotenv(_ENV_FILE, override=True)


_load_env()


class ConfigError(Exception):
    """Raised when required configuration is missing or invalid."""


class Config:
    """Central configuration for StudyBuddy.

    Uses class-level attributes so any module can do `Config.API_KEY` without
    instantiation — same pattern as the clitool project.
    """

    API_KEY: str = os.getenv("NVIDIA_API_KEY", "")
    MODEL: str = os.getenv("NVIDIA_MODEL", "meta/llama-3.1-70b-instruct")
    BASE_URL: str = os.getenv("NVIDIA_BASE_URL", "https://integrate.api.nvidia.com/v1")

    @classmethod
    def validate(cls) -> None:
        """Raise ConfigError if the API key is absent."""
        if not cls.API_KEY:
            raise ConfigError(
                "NVIDIA API key not found.\n"
                "Run [bold cyan]studybuddy --configure[/bold cyan] to set it up."
            )

    @classmethod
    def save_config(cls, api_key: str, model: str | None = None) -> None:
        """Persist the API key (and optional model) to ~/.studybuddy.env."""
        lines: list[str] = []

        # Preserve any existing lines that we are NOT overwriting
        if _ENV_FILE.exists():
            existing = _ENV_FILE.read_text(encoding="utf-8").splitlines()
            for line in existing:
                stripped = line.strip()
                if not stripped or stripped.startswith("#"):
                    lines.append(line)
                    continue
                key = stripped.split("=", 1)[0].strip()
                if key not in ("NVIDIA_API_KEY", "NVIDIA_MODEL"):
                    lines.append(line)

        lines.append(f"NVIDIA_API_KEY={api_key}")
        if model:
            lines.append(f"NVIDIA_MODEL={model}")

        _ENV_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")

    @classmethod
    def reload(cls) -> None:
        """Re-read environment variables after saving new values."""
        _load_env()
        cls.API_KEY = os.getenv("NVIDIA_API_KEY", "")
        cls.MODEL = os.getenv("NVIDIA_MODEL", "meta/llama-3.1-70b-instruct")
        cls.BASE_URL = os.getenv("NVIDIA_BASE_URL", "https://integrate.api.nvidia.com/v1")


def run_configure_wizard() -> None:
    """Interactive wizard to set up the NVIDIA API key."""
    console.print()
    console.rule("[bold cyan]StudyBuddy Configuration[/bold cyan]")
    console.print()
    console.print(
        "You need an [bold]NVIDIA NIM API key[/bold] to use StudyBuddy.\n"
        "Get one free at: https://build.nvidia.com"
    )
    console.print()

    current = Config.API_KEY
    if current:
        masked = current[:8] + "..." + current[-4:]
        console.print(f"[dim]Current key: {masked}[/dim]")

    api_key = Prompt.ask(
        "[cyan]Enter your NVIDIA API key[/cyan]",
        password=True,
        default=current or "",
    )

    if not api_key.strip():
        console.print("[red]No API key provided. Configuration cancelled.[/red]")
        return

    model = Prompt.ask(
        "[cyan]Model to use[/cyan]",
        default=Config.MODEL,
    )

    Config.save_config(api_key.strip(), model.strip())
    Config.reload()

    console.print()
    console.print("[bold green]✅ Configuration saved![/bold green]")
    console.print(
        f"[dim]Key stored at: {_ENV_FILE}[/dim]\n"
        f"[dim]Model: {Config.MODEL}[/dim]"
    )
    console.print()
