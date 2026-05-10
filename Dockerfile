# ── Build arguments ───────────────────────────────────────────────────────────
# INSTALL_WHISPER — set to false to skip openai-whisper and its PyTorch
#   dependency (~2 GB) when using Whisper API mode instead of the local CLI.
#
# CUDA_VERSION — PyTorch CUDA variant to install when INSTALL_WHISPER=true.
#   Must match the CUDA version supported by the host GPU driver.
#   Common values: cu121 (driver ≥ 525, default), cu118 (driver ≥ 450).
#   Set to cpu to force a CPU-only build (no GPU, smaller image).
ARG INSTALL_WHISPER=true
ARG CUDA_VERSION=cu121

# ── Base image ────────────────────────────────────────────────────────────────
FROM python:3.11-slim

ARG INSTALL_WHISPER
ARG CUDA_VERSION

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

# Install openai-whisper for local transcription.
# PyTorch must be installed first with the correct CUDA variant so that the
# openai-whisper package does not pull in the CPU-only torch build.
# CUDA_VERSION controls the wheel index (cu121, cu118, or cpu).
RUN if [ "$INSTALL_WHISPER" = "true" ]; then \
        if [ "$CUDA_VERSION" = "cpu" ]; then \
            pip install --no-cache-dir torch \
                --index-url https://download.pytorch.org/whl/cpu; \
        else \
            pip install --no-cache-dir torch \
                --index-url https://download.pytorch.org/whl/${CUDA_VERSION}; \
        fi \
        && pip install --no-cache-dir openai-whisper; \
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
