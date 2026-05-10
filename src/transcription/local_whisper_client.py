"""
Local Whisper transcription client.

Invokes the `whisper` CLI that ships with openai-whisper.  Audio bytes are
written to a temporary file, whisper is run as a subprocess, and the resulting
.txt file is read back as a plain string.
"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path


AVAILABLE_MODELS = [
    "tiny", "tiny.en",
    "base", "base.en",
    "small", "small.en",
    "medium", "medium.en",
    "large", "large-v1", "large-v2", "large-v3",
    "turbo",
]


class LocalWhisperClient:
    """Transcription client that calls the local `whisper` CLI via subprocess."""

    def __init__(
        self,
        model: str = "base",
        language: str = "",
        device: str = "cpu",
        task: str = "transcribe",
        threads: int = 0,
    ):
        """
        Args:
            model:    Whisper model name (tiny/base/small/medium/large/turbo).
            language: ISO language code, e.g. "en". Empty = auto-detect.
            device:   "cpu" or "cuda".
            task:     "transcribe" (same language) or "translate" (to English).
            threads:  CPU threads (0 = let whisper decide).
        """
        self.model    = model
        self.language = language
        self.device   = device
        self.task     = task
        self.threads  = threads

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    @staticmethod
    def is_available() -> bool:
        """Return True if the whisper CLI is on PATH."""
        return shutil.which("whisper") is not None

    @staticmethod
    def check() -> tuple[bool, str]:
        """Return (available, message) suitable for display in the UI."""
        if not LocalWhisperClient.is_available():
            return False, (
                "`whisper` command not found on PATH.\n"
                "Install with: pip install openai-whisper"
            )
        try:
            # whisper requires an audio arg; use --help equivalent by catching the
            # 'audio required' error — if we get there, the binary works.
            result = subprocess.run(
                ["whisper", "--model", "tiny"],
                capture_output=True, text=True, timeout=10,
            )
            # Exit 2 = argparse "required arg missing" — binary is functional
            if result.returncode in (0, 1, 2):
                return True, "whisper CLI found and functional."
            return True, f"whisper CLI found (exit {result.returncode})."
        except FileNotFoundError:
            return False, "`whisper` not found on PATH."
        except subprocess.TimeoutExpired:
            return True, "whisper CLI found (startup timed out, but binary exists)."

    def transcribe(self, audio_bytes: bytes, filename: str) -> str:
        """
        Transcribe audio bytes using the local whisper CLI.

        Args:
            audio_bytes: Raw bytes of the audio file.
            filename:    Original filename (used as temp file name so whisper
                         infers the correct extension / codec).

        Returns:
            Plain-text transcript string.

        Raises:
            RuntimeError: If whisper is not found or exits with an error.
        """
        if not self.is_available():
            raise RuntimeError(
                "whisper CLI not found on PATH. "
                "Install with: pip install openai-whisper"
            )

        with tempfile.TemporaryDirectory() as _tmpdir:
            tmpdir     = Path(_tmpdir)
            audio_path = tmpdir / filename

            audio_path.write_bytes(audio_bytes)

            cmd = [
                "whisper", str(audio_path),
                "--model",         self.model,
                "--output_dir",    str(tmpdir),
                "--output_format", "txt",
                "--task",          self.task,
                "--fp16",          "False",   # safe default; avoids CUDA FP16 errors on CPU
            ]
            if self.language:
                cmd += ["--language", self.language]
            if self.device:
                cmd += ["--device", self.device]
            if self.threads and self.threads > 0:
                cmd += ["--threads", str(self.threads)]

            try:
                result = subprocess.run(
                    cmd,
                    capture_output=True,
                    text=True,
                    timeout=1800,   # 30 min ceiling for very long files
                )
            except subprocess.TimeoutExpired as exc:
                raise RuntimeError(
                    "whisper process timed out. Try a smaller model or a shorter file."
                ) from exc
            except FileNotFoundError as exc:
                raise RuntimeError(
                    "whisper CLI not found. Install with: pip install openai-whisper"
                ) from exc

            if result.returncode != 0:
                raise RuntimeError(
                    f"whisper exited with code {result.returncode}.\n\n"
                    f"stderr:\n{result.stderr[-2000:]}"
                )

            # whisper writes <stem>.txt into output_dir
            stem     = Path(filename).stem
            txt_path = tmpdir / f"{stem}.txt"

            if not txt_path.exists():
                candidates = list(tmpdir.glob("*.txt"))
                if candidates:
                    txt_path = candidates[0]
                else:
                    raise RuntimeError(
                        "whisper completed but no .txt output was found.\n"
                        f"stdout:\n{result.stdout[-1000:]}\n"
                        f"stderr:\n{result.stderr[-1000:]}"
                    )

            return txt_path.read_text(encoding="utf-8").strip()
