# 🤖 Agentic Dev Team

Multi-agent AI system yang membangun aplikasi dari deskripsi natural language.

## Agents

| Agent | Role | Output |
|---|---|---|
| 🔍 **Analyst** | Business Analyst & System Architect | PRD, Tech Spec, DB Schema |
| 💻 **Developer** | Senior Fullstack Developer | Complete working codebase |
| 🧪 **QA** | QA Engineer & Code Reviewer | Test results, Bug report |

## Quick Start

### 1. Setup Environment

```bash
# Install uv (Python package manager)
curl -LsSf https://astral.sh/uv/install.sh | sh

# Install dependencies
cd /path/to/agentic
uv venv
source .venv/bin/activate
uv pip install -e .
```

### 2. Configure API Key

```bash
cp .env.example .env
# Edit .env and add your GEMINI_API_KEY
```

### 3. Run — Web Dashboard (Recommended)

```bash
python -m src.server
# Open http://localhost:8000
```

### 4. Run — CLI Mode

```bash
python -m src.main "Buatkan aplikasi todo list dengan Node.js dan Express"
```

## Tech Stack

- **Framework**: CrewAI (Python)
- **LLM**: Google Gemini 2.5 Flash
- **Server**: FastAPI + WebSocket
- **Frontend**: Vanilla JS + Premium Dark Theme

## Project Structure

```
agentic/
├── src/
│   ├── config/
│   │   ├── agents.yaml      # Agent definitions
│   │   └── tasks.yaml       # Task workflow
│   ├── tools/
│   │   └── project_tools.py # Custom tools
│   ├── static/
│   │   ├── index.html       # Dashboard
│   │   ├── style.css        # Dark theme
│   │   └── app.js           # Frontend logic
│   ├── crew.py              # Orchestration
│   ├── main.py              # CLI entry
│   └── server.py            # FastAPI server
├── output/                  # Generated projects
├── .env                     # API keys
└── pyproject.toml           # Dependencies
```

## How It Works

1. **You describe** what app you want to build (natural language)
2. **Analyst agent** converts it into detailed tech specification
3. **You review & approve** the spec
4. **Developer agent** builds the complete application
5. **You review & approve** the code
6. **QA agent** tests and reviews the codebase
7. **Done!** Your app is in the `output/` directory
