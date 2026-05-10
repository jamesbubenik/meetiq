# ── Build argument ────────────────────────────────────────────────────────────
# Set INSTALL_WHISPER=false to skip the openai-whisper package and its PyTorch
# dependency (~2 GB).  Do this when you plan to use Whisper API mode instead of
# the local CLI.  Default: true (full standalone image).
ARG INSTALL_WHISPER=true

# ── Base image ────────────────────────────────────────────────────────────────
FROM python:3.11-slim

ARG INSTALL_WHISPER

# ── System dependencies ───────────────────────────────────────────────────────
# ffmpeg  — required by openai-whisper for audio decoding
# curl    — used by the HEALTHCHECK
RUN apt-get update && apt-get install -y --no-install-recommends \
        ffmpeg \
        curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# ── Python dependencies ───────────────────────────────────────────────────────
# Copy only the requirements file first so Docker can cache this layer
# independently from the application source code.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Install openai-whisper for local transcription (large: ~2 GB with PyTorch).
# Skip with --build-arg INSTALL_WHISPER=false when using Whisper API mode.
RUN if [ "$INSTALL_WHISPER" = "true" ]; then \
        pip install --no-cache-dir openai-whisper; \
    fi

# ── Application source ────────────────────────────────────────────────────────
COPY src/    src/
COPY config/ config/

# ── Runtime directories ───────────────────────────────────────────────────────
# Docker volumes will overlay these at runtime; they are created here so the
# image works without any mounts during quick tests.
RUN mkdir -p data outputs transcriptions recordings LISTEN

# ── Streamlit configuration ───────────────────────────────────────────────────
ENV STREAMLIT_BROWSER_GATHER_USAGE_STATS=false \
    STREAMLIT_SERVER_HEADLESS=true \
    PYTHONUNBUFFERED=1

# ── Network ───────────────────────────────────────────────────────────────────
EXPOSE 8501

# ── Health check ──────────────────────────────────────────────────────────────
HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 \
    CMD curl -f http://localhost:8501/_stcore/health || exit 1

# ── Entrypoint ────────────────────────────────────────────────────────────────
CMD ["streamlit", "run", "src/dashboard/streamlit_app.py", \
     "--server.port=8501", \
     "--server.address=0.0.0.0"]
