"""
Global processing queue — serialises all audio/transcript jobs so that
Whisper and the LLM are never run concurrently, regardless of whether the
request comes from the dashboard or the LISTEN directory watcher.
"""

import logging
import queue
import threading
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

logger = logging.getLogger(__name__)


@dataclass
class _Job:
    label: str
    fn: Callable[..., Any]
    args: tuple = field(default_factory=tuple)
    kwargs: dict = field(default_factory=dict)
    _done: threading.Event = field(default_factory=threading.Event, init=False)
    _exc: Optional[BaseException] = field(default=None, init=False)

    def wait(self) -> None:
        """Block until the job finishes; re-raises any exception from the worker."""
        self._done.wait()
        if self._exc is not None:
            raise self._exc


class ProcessingQueue:
    """
    Singleton work queue backed by a single daemon worker thread.
    Jobs execute one at a time in FIFO order.
    """

    def __init__(self) -> None:
        self._q: queue.Queue[_Job] = queue.Queue()
        self._current: Optional[str] = None
        self._lock = threading.Lock()
        t = threading.Thread(
            target=self._worker_loop, daemon=True, name="proc-worker"
        )
        t.start()

    # ── public API ──────────────────────────────────────────────────────────

    def submit(
        self,
        label: str,
        fn: Callable[..., Any],
        *args: Any,
        wait: bool = False,
        **kwargs: Any,
    ) -> "_Job":
        """
        Enqueue fn(*args, **kwargs) under the given label and return the Job.
        Pass wait=True to block until the job completes (re-raises on failure).
        """
        job = _Job(label=label, fn=fn, args=args, kwargs=kwargs)
        self._q.put(job)
        logger.info("Queued: %s  (depth %d)", label, self._q.qsize())
        if wait:
            job.wait()
        return job

    @property
    def current(self) -> Optional[str]:
        """Label of the job currently being processed, or None."""
        with self._lock:
            return self._current

    @property
    def pending(self) -> list[str]:
        """Labels of jobs waiting in the queue (does not include the running job)."""
        with self._q.mutex:
            return [j.label for j in self._q.queue]

    @property
    def depth(self) -> int:
        """Total number of jobs in the queue (not counting the running job)."""
        return self._q.qsize()

    # ── worker ──────────────────────────────────────────────────────────────

    def _worker_loop(self) -> None:
        while True:
            job = self._q.get()
            with self._lock:
                self._current = job.label
            logger.info("Starting: %s", job.label)
            try:
                job.fn(*job.args, **job.kwargs)
            except Exception as exc:  # noqa: BLE001
                logger.exception("Job failed: %s", job.label)
                job._exc = exc
            finally:
                with self._lock:
                    self._current = None
                self._q.task_done()
                job._done.set()
                logger.info("Finished: %s", job.label)


# ── module-level singleton ───────────────────────────────────────────────────

_instance: Optional[ProcessingQueue] = None
_init_lock = threading.Lock()


def get_processing_queue() -> ProcessingQueue:
    """Return the process-wide singleton ProcessingQueue."""
    global _instance
    if _instance is None:
        with _init_lock:
            if _instance is None:
                _instance = ProcessingQueue()
    return _instance
