# MeetIQ

![Python](https://img.shields.io/badge/python-3.11+-blue.svg)
![License](https://img.shields.io/badge/license-MIT-green.svg)
![CI](https://github.com/jamesbubenik/meetiq/actions/workflows/ci.yml/badge.svg)
![LLM](https://img.shields.io/badge/LLM-local--first-orange.svg)

A **local-first meeting intelligence pipeline** that transcribes audio recordings with Whisper, summarizes them with a local LLM, and makes results searchable through a Streamlit dashboard — with no cloud APIs required.

---

## The Problem

Engineering and operations teams generate enormous amounts of valuable signal in their meetings — decisions made, risks raised, action items assigned, blockers surfaced. This information lives in flat transcript files, notes documents, or people's memories, making it nearly impossible to track across sprints, releases, and stakeholders.

Manual review is slow, inconsistent, and doesn't scale. Existing AI meeting tools require cloud APIs, SaaS subscriptions, and uploading potentially sensitive meeting content to third-party servers.

## The Solution

MeetIQ processes your audio and transcripts locally and produces:

- **Meeting summaries** — concise overviews of what was discussed
- **Key points** — the most important takeaways
- **Action items** — who owns what and when it's due
- **Searchable index** — TF-IDF search across all meeting transcripts

All results are stored in a local SQLite database, indexed for search, and exportable as Markdown.

---

## Dashboard

| Meetings — summary view | Meetings — transcript view |
|---|---|
| ![Meeting summary](screenshots/dashboard_meetings.png) | ![Transcript view](screenshots/dashboard_transcript.png) |

| Process Audio | Settings |
|---|---|
| ![Process Audio](screenshots/dashboard_process.png) | ![Settings](screenshots/dashboard_settings.png) |

---

## Architecture

```mermaid
flowchart TD
    A[Audio / .mp3] --> B[Whisper Transcription]
    B --> C[transcript .txt]
    C --> D[Summarizer]
    D --> E{LLM Backend}
    E -->|openai_compatible| F[Local LLM Server]
    D --> G[MeetingRecord]
    G --> H[(SQLite DB)]
    G --> I[MarkdownReporter]
    C --> J[SearchIndex TF-IDF]
    J --> K[(search_index.pkl)]
    H --> L[Streamlit Dashboard]
    K --> L
    I --> M[outputs/*.md]
```

---

## Tech Stack

| Component | Technology |
|-----------|-----------|
| Transcription | openai-whisper (local CLI) or Whisper API |
| LLM interface | OpenAI-compatible client (LM Studio, Ollama, vLLM) |
| Data models | Pydantic v2 |
| CLI | Typer + Rich |
| Storage | SQLite (stdlib) |
| Search | scikit-learn TF-IDF |
| Config | PyYAML + python-dotenv |
| Dashboard | Streamlit |
| Testing | pytest |

---

## Quick Start — Docker (Recommended)

The easiest way to run the application. Docker handles all dependencies including ffmpeg and openai-whisper.

### Prerequisites

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) (Mac / Windows) or Docker Engine + Docker Compose plugin (Linux)
- A local LLM server running on the host machine ([LM Studio](https://lmstudio.ai/), [Ollama](https://ollama.ai/), or any OpenAI-compatible endpoint)

**Linux only — Docker socket permissions**

If you see `permission denied while trying to connect to the Docker daemon socket`, your user does not have access to the Docker socket. Fix it by adding your user to the `docker` group:

```bash
sudo usermod -aG docker $USER
newgrp docker          # apply without logging out, or log out and back in
```

Verify it worked:

```bash
docker info            # should succeed without sudo
```

**Linux / Windows WSL2 — NVIDIA GPU support**

To use the GPU for Whisper transcription, install the [NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html) on the host:

```bash
# Add the NVIDIA package repository
curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey \
  | sudo gpg --dearmor -o /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg
curl -s -L https://nvidia.github.io/libnvidia-container/stable/deb/nvidia-container-toolkit.list \
  | sed 's#deb https://#deb [signed-by=/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg] https://#g' \
  | sudo tee /etc/apt/sources.list.d/nvidia-container-toolkit.list

sudo apt-get update && sudo apt-get install -y nvidia-container-toolkit
sudo nvidia-ctk runtime configure --runtime=docker
sudo systemctl restart docker
```

Verify the GPU is visible inside Docker:

```bash
docker run --rm --gpus all nvidia/cuda:12.1.0-base-ubuntu22.04 nvidia-smi
```

> **CUDA version:** The default build uses `cu121` (CUDA 12.1), which requires NVIDIA driver ≥ 525. If your driver is older, pass `CUDA_VERSION=cu118` (driver ≥ 450) when building:
> ```bash
> CUDA_VERSION=cu118 docker compose up --build
> ```
> To check your driver version: `nvidia-smi`

### 1. Clone and configure

```bash
git clone https://github.com/jamesbubenik/meetiq.git
cd meetiq

# Copy the example environment file
cp .env.example .env
```

Edit `.env` to point to your LLM server:

```dotenv
OPENAI_BASE_URL=http://host.docker.internal:1234/v1   # LM Studio default
OPENAI_API_KEY=not-needed-for-local
OPENAI_MODEL=your-model-name
```

> **`host.docker.internal`** resolves to the host machine from inside the container on Docker Desktop (Mac/Windows) and on Linux with the `extra_hosts` entry in `docker-compose.yml`.

### 2. Build and start

```bash
docker compose up --build
```

The first build downloads Python packages and the Whisper model files (~2–4 GB depending on the Whisper model). Subsequent starts are fast.

Open the dashboard at **http://localhost:8501**.

### 3. Process meetings

**Via the dashboard:** Open the **Process Audio** tab and upload `.mp3`, `.m4a`, or `.wav` files.

**Via the LISTEN folder:** Drop audio files into the `LISTEN/` directory in the project root. The watcher detects them and processes them automatically.

**Via the CLI inside the container:**

```bash
# Process a single file
docker compose exec app python -m src.cli process recordings/meeting.mp3

# Process all files in a directory
docker compose exec app python -m src.cli process recordings/

# List stored meetings
docker compose exec app python -m src.cli list

# Show a meeting summary
docker compose exec app python -m src.cli show 20260428_standup

# Search across transcripts
docker compose exec app python -m src.cli search "action items"
```

### Volume structure

| Host path | Container path | Purpose |
|-----------|---------------|---------|
| Docker named volume | `/app/data/` | SQLite database and search index |
| Docker named volume | `/root/.cache/whisper/` | Whisper model files |
| `./LISTEN/` | `/app/LISTEN/` | Drop zone — files here are auto-processed |
| `./recordings/` | `/app/recordings/` | Audio files after processing |
| `./transcriptions/` | `/app/transcriptions/` | Generated transcript `.txt` files |
| `./outputs/` | `/app/outputs/` | Generated summary `.md` files |
| `./config/` | `/app/config/` | `settings.yml` and `prompts.yml` |

The five bind-mount directories (`LISTEN`, `recordings`, `transcriptions`, `outputs`, `config`) are created automatically in the project root when you first run `docker compose up`. You can access them directly from your host machine — no need to enter the container.

The two named volumes (`app_data`, `whisper_models`) are managed by Docker internally. If you prefer to map them to specific folders on your machine instead, replace the named-volume entries in `docker-compose.yml`:

```yaml
# Default (Docker-managed named volumes):
volumes:
  - app_data:/app/data
  - whisper_models:/root/.cache/whisper

# Replace with absolute host paths to pin them to a local folder:
volumes:
  - /your/local/path/data:/app/data
  - /your/local/path/whisper-cache:/root/.cache/whisper
```

On **Windows** use a drive-letter path:

```yaml
volumes:
  - C:/MeetIQ/data:/app/data
  - C:/MeetIQ/whisper-cache:/root/.cache/whisper
```

> The `data` folder contains `meetiq.db` (the SQLite database) and `search_index.pkl`. Mapping it to a local path makes manual backups straightforward and keeps your meeting data visible outside Docker.

### Stopping and restarting

```bash
# Stop
docker compose down

# Stop and remove all data volumes (destructive — deletes database)
docker compose down -v

# Restart without rebuilding
docker compose up
```

### Building without Whisper (API mode)

If you use a Whisper API endpoint instead of the local CLI, skip the ~2 GB Whisper/PyTorch install:

```bash
docker compose build --build-arg INSTALL_WHISPER=false
```

Then configure the Whisper API in the dashboard under **Settings → Whisper → API mode**.

---

## Manual Installation

### Prerequisites

- Python 3.11+
- ffmpeg (required by openai-whisper): `brew install ffmpeg` / `apt install ffmpeg`

### Steps

```bash
git clone https://github.com/jamesbubenik/meetiq.git
cd meetiq

python -m venv .venv
source .venv/bin/activate      # Linux / macOS
.venv\Scripts\activate         # Windows

pip install -r requirements.txt
pip install openai-whisper      # optional — for local transcription

cp .env.example .env
# Edit .env with your LLM server URL
```

### Launch the dashboard

```bash
streamlit run src/dashboard/streamlit_app.py
```

### CLI commands

```bash
python -m src.cli process recordings/          # process all files in a directory
python -m src.cli process recordings/foo.mp3   # process a single audio file
python -m src.cli list                         # list all stored meetings
python -m src.cli show <stem>                  # show a meeting by filename stem
python -m src.cli search "project update"      # search across transcripts
python -m src.cli listen                       # watch LISTEN/ for new audio files
```

---

## Windows Desktop App

MeetIQ includes a system tray launcher that runs the dashboard as a native-feeling Windows application — with a taskbar icon you can pin, a tray icon for minimising, and no visible terminal window.

### Quick setup (shortcut method)

Requires a manual installation (see above) with `pip install -r requirements.txt`.

```powershell
.\create_shortcut.ps1
```

This places a **MeetIQ** shortcut on your Desktop.

1. Double-click the shortcut — MeetIQ opens in your browser and a tray icon appears.
2. Right-click the **MeetIQ** icon in the taskbar → **Pin to taskbar**.

From then on, click the pinned icon to launch MeetIQ at any time. Closing the browser does **not** stop the server — use the tray icon menu → **Quit** to shut down completely.

### Standalone executable (optional)

Build a self-contained `MeetIQ.exe` that runs without a Python installation:

```powershell
.\build_windows.ps1
```

The output is `dist\MeetIQ\MeetIQ.exe`. Pin that executable to the taskbar using the same steps above. Pass `-Clean` to do a fresh build:

```powershell
.\build_windows.ps1 -Clean
```

> The first build takes several minutes and produces ~500 MB because it bundles Python, Streamlit, and all dependencies.

---

## Configuration

### `config/settings.yml`

Controls all application behaviour. The bind-mounted `./config/` directory means changes take effect on container restart without a rebuild.

Key settings:

```yaml
llm:
  openai_compatible:
    base_url: http://host.docker.internal:1234/v1
    model: your-model-name
    temperature: 0.1
    max_tokens: 32000

transcription:
  mode: local          # local (Whisper CLI) or api (Whisper API)
  local_whisper:
    model: turbo       # tiny / base / small / medium / large / turbo
    device: cpu        # cpu or cuda

listen:
  directory: LISTEN    # folder watched for new audio files
  stable_secs: 3       # seconds a file must be unchanged before processing
```

### Environment variables

All variables from `.env` are loaded automatically. Key overrides:

| Variable | Default | Description |
|----------|---------|-------------|
| `OPENAI_BASE_URL` | `http://host.docker.internal:1234/v1` | LLM server endpoint |
| `OPENAI_API_KEY` | `not-needed-for-local` | API key (blank for local servers) |
| `OPENAI_MODEL` | `local-model` | Model name sent with each request |
| `DB_PATH` | `/app/data/meetiq.db` | SQLite database path |
| `SEARCH_INDEX_PATH` | `/app/data/search_index.pkl` | Search index path |

---

## Running Tests

Tests run entirely offline using a mock LLM — no model server or audio files required.

```bash
# Manual installation
pytest tests/ -v

# Docker
docker compose exec app pip install pytest pytest-cov
docker compose exec app pytest tests/ -v
```

The test suite covers: CLI commands, storage CRUD, Pydantic model validation, TF-IDF search, text chunking, transcript date/title parsing, and the summarizer's JSON extraction fallbacks. All tests use `MockLLM` and `tmp_path` isolation.

---

## Skills Demonstrated

| Skill | Where |
|-------|-------|
| **Pydantic v2** — typed models, JSON serialization, field validators | `src/models.py` |
| **Abstract base classes** — swappable LLM backends | `src/llm/base.py`, `src/llm/mock_llm.py` |
| **SQLite** — schema design, upsert patterns, JSON column storage | `src/storage/sqlite_store.py` |
| **TF-IDF search** — scikit-learn vectorization, cosine similarity, index persistence | `src/storage/search_index.py` |
| **CLI design** — Typer, Rich formatting, environment config | `src/cli.py` |
| **Concurrency** — thread-safe processing queue, file watcher, daemon threads | `src/processing_queue.py`, `src/watcher.py` |
| **Streamlit** — multi-tab dashboard, session state, background threads | `src/dashboard/streamlit_app.py` |
| **Docker** — multi-volume Compose setup, build args, health checks | `Dockerfile`, `docker-compose.yml` |
| **Prompt engineering** — structured JSON output from local LLMs | `config/prompts.yml`, `src/extraction/summarizer.py` |
| **pytest** — fixtures, `tmp_path`, monkeypatching, offline testing | `tests/` |

---

## Project Status

This is a **portfolio / personal-use project**, not a production system. It is actively used for local meeting summarization and demonstrates end-to-end design decisions across the full stack: data modelling, persistence, search, async processing, CLI, web UI, and containerisation.

---

## License

MIT — see [LICENSE](LICENSE).
