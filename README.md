
# Ollama Chat (FastAPI)

A minimal, beginner-friendly chat UI that sends prompts to a **local** Ollama
instance. No cloud services, no databases, no frontend framework.

## Prerequisites

1. **Install Ollama** — https://ollama.com (Windows/macOS/Linux)
2. **Pull a model** — this app defaults to `qwen3:8b`. In a terminal run:

   ```powershell
   ollama pull qwen3:8b
   ```

   If you prefer a different model, change the `OLLAMA_MODEL` environment
   variable (see "Configuration" below).

3. **Start Ollama** — leave it running in the background:

   ```powershell
   ollama serve
   ```

## Install & run

```powershell
# 1. Create and activate a virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Install dependencies
pip install -r requirements.txt

# 3. Start the app (Ollama must already be running)
uvicorn main:app --reload --host 127.0.0.1 --port 8000
```

Open <http://127.0.0.1:8000>.

## Endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/` | Serve the HTML chat UI |
| GET | `/health` | Return `200` if Ollama is reachable, `503` otherwise |
| POST | `/chat` | Body `{"prompt": "..."}` → forward to Ollama, return `{"response": "..."}` |

## Configuration

Environment variables (all optional):

| Variable | Default | Meaning |
|----------|---------|---------|
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Ollama host |
| `OLLAMA_MODEL` | `qwen3:8b` | Model to generate with |
| `HEALTH_TIMEOUT` | `3` | Seconds before `/health` gives up |
| `CHAT_TIMEOUT` | `120` | Seconds before a chat request gives up |

Example (PowerShell):

```powershell
$env:OLLAMA_MODEL="qwen3:4b"
uvicorn main:app --reload --host 127.0.0.1 --port 8000
```

## File layout

```
my_first_ai_app/
├── main.py        # FastAPI app, Ollama client, routes
├── index.html     # Vanilla HTML/CSS/JS chat UI
├── requirements.txt
└── README.md
```

## Notes

* The app binds to `127.0.0.1` by default. Do **not** expose it on `0.0.0.0`
  in production — there is no authentication on the chat endpoint.
* Chat is stateless: each prompt is sent to Ollama on its own, with no
  conversation memory. That keeps the first version simple and easy to debug.