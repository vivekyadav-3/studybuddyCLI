# 📚 StudyBuddy CLI

An AI-powered terminal tool that converts any topic or text file into interactive
**flashcards** and **quizzes** — right in your terminal.

Built with **Python**, **NVIDIA NIM API**, **Rich**, and **Typer**.

---

## ✨ Features

| Feature | Command |
|---|---|
| Generate flashcards from a topic | `studybuddy "Python decorators"` |
| Generate flashcards from a file | `studybuddy --file notes.txt` |
| Interactive quiz from a topic | `studybuddy "System Design" --quiz` |
| Interactive quiz from a file | `studybuddy --file notes.txt --quiz` |
| Set card / question count | `studybuddy "OS concepts" --count 15` |
| Review saved flashcards | `studybuddy --review` |
| Review by topic | `studybuddy --review "Python"` |
| View quiz score history | `studybuddy --history` |
| Clear saved cards | `studybuddy --clear` |
| Setup API key | `studybuddy --configure` |

---

## 🚀 Installation

### 1. Clone the repo

```bash
git clone https://github.com/vivekyadav-3/StudyBuddy-CLI.git
cd StudyBuddy-CLI
```

### 2. Install (editable mode — registers the global `studybuddy` command)

```bash
pip install -e .
```

### 3. Configure your API key

```bash
studybuddy --configure
```

Get a free NVIDIA NIM API key at [build.nvidia.com](https://build.nvidia.com).

Or create a `.env` file in the project root:

```env
NVIDIA_API_KEY=nvapi-...
NVIDIA_MODEL=meta/llama-3.1-70b-instruct
NVIDIA_BASE_URL=https://integrate.api.nvidia.com/v1
```

---

## 🎮 Usage Examples

```bash
# 10 flashcards on Python generators (default)
studybuddy "Python generators"

# 5-question quiz on system design
studybuddy "System Design" --quiz --count 5

# Flashcards from your own notes
studybuddy --file lecture_notes.md

# Review all saved cards
studybuddy --review

# Review only Python cards
studybuddy --review "Python"

# See your quiz score history
studybuddy --history
```

### Flashcard Controls

```
[Enter] Flip card    [n] Next    [p] Previous
[k]     Mark Known   [q] Quit
```

### Quiz Controls

Type `a`, `b`, `c`, or `d` and press Enter for each question.

---

## 🏗️ Project Structure

```
studybuddy/
├── studybuddy/
│   ├── __init__.py     ← Version
│   ├── __main__.py     ← python -m studybuddy
│   ├── cli.py          ← All Typer commands (entry point)
│   ├── config.py       ← API key loading + wizard
│   ├── ai_client.py    ← NVIDIA NIM API calls + JSON parsing
│   ├── flashcard.py    ← Flashcard dataclass + manager
│   ├── quiz.py         ← QuizQuestion + interactive runner
│   └── storage.py      ← JSON persistence (~/.studybuddy_*.json)
├── setup.py
├── requirements.txt
└── .env                ← NOT committed to git
```

---

## 🧠 Technical Concepts Demonstrated

| Concept | Location |
|---|---|
| `@dataclass` | `Flashcard`, `QuizQuestion`, `QuizResult` |
| JSON parsing + fallback | `ai_client._extract_json()` |
| Prompt Engineering | Structured prompts forcing JSON-only output |
| `uuid` module | Unique ID per flashcard |
| `pathlib.Path` | Cross-platform file paths throughout |
| `@classmethod` pattern | `Config.validate()`, `Config.reload()` |
| Custom exceptions | `APIError`, `InvalidResponseError`, `ConfigError` |
| Context managers | File reading (`with open(...)`) |
| Type hints | All functions fully typed |
| Package structure | `__init__.py`, `__main__.py`, `setup.py` |
| Rich TUI | Panels, tables, spinners, progress |

---

## 📁 Data Storage

StudyBuddy stores data in your home directory:

- `~/.studybuddy_cards.json` — saved flashcards
- `~/.studybuddy_history.json` — quiz score history
- `~/.studybuddy.env` — API key (set by `--configure`)

---

## 📄 License

MIT © Vivek Yadav
