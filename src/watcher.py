"""
File watcher for the LISTEN directory.

Monitors a directory for new audio files and triggers the full processing
pipeline once each file's write is confirmed complete. Write-complete
detection works by requiring the file size to remain unchanged for
STABLE_SECS consecutive seconds, then attempting an exclusive open to
verify no writer still holds the handle (critical on Windows).
"""

import logging
import threading
import time
from pathlib import Path
from typing import Optional

from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer

logger = logging.getLogger(__name__)

WATCH_EXTENSIONS = {".mp3", ".m4a", ".wav", ".webm", ".ogg", ".mp4", ".mpeg", ".mpga"}
POLL_INTERVAL = 1


def _stable_secs() -> int:
    """Read stable_secs from settings, fall back to 3."""
    try:
        import yaml
        cfg_path = Path(__file__).parent.parent / "config" / "settings.yml"
        if cfg_path.exists():
            cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
            return int(cfg.get("listen", {}).get("stable_secs", 3))
    except Exception:
        pass
    return 3


class _PendingFile:
    __slots__ = ("path", "last_size", "stable_since")

    def __init__(self, path: Path) -> None:
        self.path = path
        self.last_size: int = -1
        self.stable_since: Optional[float] = None


def _is_write_complete(pf: _PendingFile) -> bool:
    """
    Return True when the file has been size-stable for STABLE_SECS seconds
    and can be opened for reading (i.e. no writer holds an exclusive handle).
    """
    try:
        current_size = pf.path.stat().st_size
    except FileNotFoundError:
        return False

    now = time.monotonic()

    if current_size != pf.last_size:
        pf.last_size = current_size
        pf.stable_since = now
        return False

    if pf.stable_since is None:
        pf.stable_since = now
        return False

    if time.monotonic() - pf.stable_since < _stable_secs():
        return False

    # Size has been stable — confirm no writer holds the file (Windows).
    try:
        fd = pf.path.open("rb")
        fd.close()
    except OSError:
        pf.stable_since = now  # reset; writer still active
        return False

    return True


class _AudioEventHandler(FileSystemEventHandler):
    def __init__(self, pending: dict, lock: threading.Lock) -> None:
        super().__init__()
        self._pending = pending
        self._lock = lock

    def _enqueue(self, path_str: str) -> None:
        p = Path(path_str)
        if p.suffix.lower() not in WATCH_EXTENSIONS:
            return
        with self._lock:
            if p not in self._pending:
                logger.info("Detected: %s — waiting for write to complete…", p.name)
                self._pending[p] = _PendingFile(p)

    def on_created(self, event):
        if not event.is_directory:
            self._enqueue(event.src_path)

    def on_moved(self, event):
        # Handles atomic-write patterns (write to tmp, rename to final)
        if not event.is_directory:
            self._enqueue(event.dest_path)


def _process_file(audio_path: Path) -> None:
    """
    Run the full pipeline on one audio file (called in a worker thread).

    Transcription (Whisper) and summarization (LLM) are handled in separate
    try/except blocks so a missing LLM server does not lose the transcript.
    """
    from src.cli import (
        _get_llm,
        _get_output_dir,
        _get_store,
        _get_transcriptions_dir,
        _process_single,
        _transcribe_audio,
    )

    logger.info("Transcribing: %s", audio_path.name)

    # Resolve the recordings directory from settings.
    def _recordings_dir() -> Path:
        import yaml
        cfg_path = Path(__file__).parent.parent / "config" / "settings.yml"
        cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) if cfg_path.exists() else {}
        d = Path(cfg.get("transcription", {}).get("recordings_dir", "recordings"))
        d.mkdir(parents=True, exist_ok=True)
        return d

    # ── Step 1: transcription (Whisper) ────────────────────────────────────
    transcriptions_dir = _get_transcriptions_dir()
    txt_path = transcriptions_dir / f"{audio_path.stem}.txt"

    if txt_path.exists():
        logger.info("Transcript already exists, skipping Whisper: %s", txt_path.name)
    else:
        try:
            transcript = _transcribe_audio(audio_path)
            txt_path.write_text(transcript, encoding="utf-8")
            logger.info("Transcript saved: %s", txt_path)
        except Exception:
            logger.exception(
                "Transcription failed for %s — file left in LISTEN for retry.",
                audio_path.name,
            )
            return  # leave the file in LISTEN so the user can retry

    # Transcription succeeded — move the source file to recordings/.
    try:
        dest = _recordings_dir() / audio_path.name
        audio_path.replace(dest)
        logger.info("Moved to recordings: %s", dest)
    except Exception:
        logger.warning("Could not move %s to recordings — file remains in LISTEN.", audio_path.name)

    # ── Step 2: summarization (LLM) ────────────────────────────────────────
    try:
        llm = _get_llm()
        store = _get_store()
        output_dir = _get_output_dir()
        _process_single(txt_path, llm, store, output_dir, transcriptions_dir)
        logger.info("Finished:   %s", audio_path.name)
    except Exception:
        logger.error(
            "Summarization failed for %s — transcript is safe at %s\n"
            "        Retry once the LLM server is running:\n"
            "          python -m src.cli process \"%s\"",
            audio_path.name,
            txt_path,
            txt_path,
        )
        logger.debug("LLM error detail:", exc_info=True)


def watch(listen_dir: Path, stop_event: Optional[threading.Event] = None) -> None:
    """
    Block-watching *listen_dir* for new audio files.

    Each detected file is queued and processed only after its write is
    confirmed complete. Returns when *stop_event* is set or KeyboardInterrupt.
    """
    listen_dir.mkdir(parents=True, exist_ok=True)
    logger.info("Watching %s for new audio files…", listen_dir)

    pending: dict[Path, _PendingFile] = {}
    lock = threading.Lock()

    handler = _AudioEventHandler(pending, lock)
    observer = Observer()
    observer.schedule(handler, str(listen_dir), recursive=False)
    observer.start()

    if stop_event is None:
        stop_event = threading.Event()

    try:
        while not stop_event.is_set():
            time.sleep(POLL_INTERVAL)
            ready: list[Path] = []
            with lock:
                for p, pf in list(pending.items()):
                    if _is_write_complete(pf):
                        ready.append(p)
                        del pending[p]
            for p in ready:
                logger.info("Write complete — queuing %s", p.name)
                from src.processing_queue import get_processing_queue
                get_processing_queue().submit(p.name, _process_file, p)
    except KeyboardInterrupt:
        pass
    finally:
        observer.stop()
        observer.join()
        logger.info("Watcher stopped.")
