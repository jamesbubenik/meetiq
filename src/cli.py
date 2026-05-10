"""
Command-line interface for MeetIQ.

Usage:
    python -m src.cli process recordings/
    python -m src.cli process recordings/meeting.mp3
    python -m src.cli list
    python -m src.cli show meeting_stem
    python -m src.cli search "project update"
"""

import hashlib
import logging
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import typer
import yaml
from dotenv import load_dotenv
from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.table import Table

load_dotenv()

app = typer.Typer(
    name="meeting-intel",
    help="Local-first meeting transcription and summarization pipeline",
    add_completion=False,
)
console = Console()

AUDIO_EXTENSIONS = {".mp3", ".mp4", ".m4a", ".wav", ".webm", ".ogg", ".mpeg", ".mpga"}
TEXT_EXTENSIONS = {".txt"}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _load_settings() -> dict:
    settings_path = Path(__file__).parent.parent / "config" / "settings.yml"
    if settings_path.exists():
        with open(settings_path, encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
    return {}


def _get_llm():
    from src.llm.openai_compatible_client import OpenAICompatibleClient

    settings = _load_settings()
    llm_cfg = settings.get("llm", {}).get("openai_compatible", {})

    base_url    = os.getenv("OPENAI_BASE_URL", llm_cfg.get("base_url", "http://localhost:1234/v1"))
    api_key     = os.getenv("OPENAI_API_KEY",  llm_cfg.get("api_key",  "not-needed-for-local"))
    model       = os.getenv("OPENAI_MODEL",    llm_cfg.get("model",    "local-model"))
    temperature = float(llm_cfg.get("temperature", 0.1))
    max_tokens  = int(llm_cfg.get("max_tokens", 2048))
    timeout     = int(llm_cfg.get("timeout", 120))

    console.print(f"[dim]LLM endpoint: {base_url}  model: {model}[/dim]")
    return OpenAICompatibleClient(
        base_url=base_url,
        api_key=api_key,
        model=model,
        temperature=temperature,
        max_tokens=max_tokens,
        timeout=timeout,
    )


def _get_store():
    from src.storage.sqlite_store import SQLiteStore
    settings = _load_settings()
    db_path = os.getenv(
        "DB_PATH",
        settings.get("storage", {}).get("db_path", "meetiq.db"),
    )
    return SQLiteStore(db_path=db_path)


def _get_search_index_path() -> str:
    settings = _load_settings()
    return os.getenv(
        "SEARCH_INDEX_PATH",
        settings.get("storage", {}).get("search_index_path", "search_index.pkl"),
    )


def _get_output_dir() -> Path:
    settings = _load_settings()
    output_dir = Path(settings.get("output", {}).get("directory", "outputs"))
    output_dir.mkdir(parents=True, exist_ok=True)
    return output_dir


def _get_transcriptions_dir() -> Path:
    settings = _load_settings()
    d = Path(settings.get("transcription", {}).get("transcriptions_dir", "transcriptions"))
    d.mkdir(parents=True, exist_ok=True)
    return d


def _make_meeting_id(source_file: str) -> str:
    name = Path(source_file).stem
    return hashlib.md5(name.encode()).hexdigest()[:12]


def _get_transcriber():
    """Return a transcription client based on settings."""
    from src.transcription.local_whisper_client import LocalWhisperClient

    settings = _load_settings()
    t_cfg = settings.get("transcription", {})
    mode = t_cfg.get("mode", "local")

    if mode == "local":
        lw_cfg = t_cfg.get("local_whisper", {})
        return LocalWhisperClient(
            model=lw_cfg.get("model", "base"),
            language=lw_cfg.get("language", ""),
            device=lw_cfg.get("device", "cpu"),
            task=lw_cfg.get("task", "transcribe"),
            threads=int(lw_cfg.get("threads", 0)),
        )
    else:
        from src.transcription.whisper_client import WhisperClient
        w_cfg = t_cfg.get("whisper", {})
        return WhisperClient(
            base_url=os.getenv("WHISPER_BASE_URL", w_cfg.get("base_url", "https://api.openai.com/v1")),
            api_key=os.getenv("WHISPER_API_KEY", w_cfg.get("api_key", "")),
            model=w_cfg.get("model", "whisper-1"),
            language=w_cfg.get("language", ""),
            timeout=int(w_cfg.get("timeout", 300)),
        )


def _transcribe_audio(audio_path: Path) -> str:
    """Transcribe an audio file and return the transcript text."""
    transcriber = _get_transcriber()
    audio_bytes = audio_path.read_bytes()
    return transcriber.transcribe(audio_bytes, audio_path.name)


def _process_single(file_path: Path, llm, store, output_dir: Path, transcriptions_dir: Path) -> None:
    """Process one audio or text file: transcribe if needed, summarize, store."""
    from src.chunking import chunk_text
    from src.extraction.summarizer import Summarizer
    from src.models import MeetingMetadata, TranscriptChunk

    from src.reporting.markdown_reporter import MarkdownReporter
    from src.storage.search_index import SearchIndex
    from src.transcript_loader import extract_date_from_text, extract_title_from_text

    stem = file_path.stem
    settings = _load_settings()
    chunk_size = settings.get("chunking", {}).get("chunk_size", 500)
    overlap = settings.get("chunking", {}).get("overlap", 50)

    # Step 1: get transcript text
    suffix = file_path.suffix.lower()
    if suffix in AUDIO_EXTENSIONS:
        console.print(f"  [dim]Transcribing {file_path.name}...[/dim]")
        transcript_text = _transcribe_audio(file_path)
        txt_path = transcriptions_dir / f"{stem}.txt"
        txt_path.write_text(transcript_text, encoding="utf-8")
        console.print(f"  [dim]Transcript saved → {txt_path}[/dim]")
        source_label = str(file_path)
    elif suffix in TEXT_EXTENSIONS:
        transcript_text = file_path.read_text(encoding="utf-8")
        source_label = str(file_path)
    else:
        console.print(f"  [yellow]Skipping unsupported file type: {file_path.name}[/yellow]")
        return

    # Step 2: summarize
    summarizer = Summarizer(llm)
    record = summarizer.summarize(transcript_text, source_label)

    # Step 3: store metadata + record
    meeting_id = _make_meeting_id(source_label)
    metadata = MeetingMetadata(
        meeting_id=meeting_id,
        title=record.meeting_title,
        source_file=source_label,
        date=record.meeting_date,
        ingested_at=datetime.now(timezone.utc).isoformat(),
    )
    store.save_meeting_metadata(metadata)
    store.save_record(record)

    # Step 4: build search index chunk for this file
    search_index_path = _get_search_index_path()
    search_index = SearchIndex()
    if Path(search_index_path).exists():
        search_index.load(search_index_path)

    chunks_text = chunk_text(transcript_text, chunk_size=chunk_size, overlap=overlap)
    chunks = [
        TranscriptChunk(
            chunk_id=f"{meeting_id}_{i}",
            meeting_id=meeting_id,
            text=chunk,
            chunk_index=i,
        )
        for i, chunk in enumerate(chunks_text)
    ]
    if chunks:
        search_index.add_chunks(chunks)
        search_index.save(search_index_path)

    # Step 5: write output report
    md_path = output_dir / f"{stem}.md"
    md_path.write_text(MarkdownReporter().generate(record), encoding="utf-8")

    console.print(
        f"  [green]Done:[/green] {file_path.name} → {md_path}"
    )


# ---------------------------------------------------------------------------
# CLI Commands
# ---------------------------------------------------------------------------

@app.command()
def process(
    path: Path = typer.Argument(
        ..., help="MP3 file, audio file, or directory of files to process"
    ),
) -> None:
    """
    Transcribe (if audio) and summarize meeting files, then store results.

    Accepts a single file or a directory. Audio files are transcribed with
    Whisper; .txt files are summarized directly. Results are stored in SQLite
    and written to outputs/.
    """
    if not path.exists():
        console.print(f"[red]Path not found: {path}[/red]")
        raise typer.Exit(1)

    llm = _get_llm()
    store = _get_store()
    output_dir = _get_output_dir()
    transcriptions_dir = _get_transcriptions_dir()

    files: list[Path] = []
    if path.is_dir():
        for ext in sorted(AUDIO_EXTENSIONS | TEXT_EXTENSIONS):
            files.extend(sorted(path.glob(f"*{ext}")))
        if not files:
            console.print("[yellow]No supported files found in directory.[/yellow]")
            raise typer.Exit(0)
        console.print(Panel(f"[bold]Processing {len(files)} file(s) from:[/bold] {path}"))
    else:
        files = [path]
        console.print(Panel(f"[bold]Processing:[/bold] {path.name}"))

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
    ) as progress:
        task = progress.add_task("Processing...", total=len(files))
        for f in files:
            progress.update(task, description=f"Processing {f.name}...")
            try:
                _process_single(f, llm, store, output_dir, transcriptions_dir)
            except Exception as exc:
                console.print(f"  [red]Error processing {f.name}:[/red] {exc}")
            progress.advance(task)

    console.print(f"\n[bold green]Done![/bold green] Reports in [cyan]{output_dir}/[/cyan]")


@app.command(name="list")
def list_meetings() -> None:
    """List all stored meetings."""
    store = _get_store()
    meetings = store.get_all_meetings()

    if not meetings:
        console.print("[yellow]No meetings stored yet. Run [bold]process[/bold] first.[/yellow]")
        raise typer.Exit(0)

    table = Table(title=f"Stored Meetings ({len(meetings)})")
    table.add_column("Stem", style="cyan")
    table.add_column("Title", style="white")
    table.add_column("Date", style="yellow")
    table.add_column("Source", style="dim")

    for m in meetings:
        stem = Path(m.source_file).stem
        table.add_row(stem, m.title[:60], m.date, Path(m.source_file).name)

    console.print(table)


@app.command()
def show(
    name: str = typer.Argument(..., help="Filename stem of the meeting to display"),
) -> None:
    """Show the stored summary for a meeting by its filename stem."""
    store = _get_store()
    record = store.get_record_by_stem(name)

    if record is None:
        console.print(f"[red]No record found for:[/red] {name!r}")
        console.print("[dim]Run [bold]list[/bold] to see available meetings.[/dim]")
        raise typer.Exit(1)

    console.print(Panel(f"[bold]{record.meeting_title}[/bold]"))
    console.print(f"[bold]Date:[/bold] {record.meeting_date}")
    console.print(f"[bold]Source:[/bold] {record.source_file}")
    console.print(f"\n[bold]Summary[/bold]\n{record.summary}")

    if record.key_points:
        console.print("\n[bold]Key Points[/bold]")
        for point in record.key_points:
            console.print(f"  • {point}")


@app.command()
def search(
    query: str = typer.Argument(..., help="Search query"),
    top_k: int = typer.Option(5, "--top-k", "-k", help="Number of results to return"),
) -> None:
    """Search transcript content using TF-IDF similarity."""
    from src.storage.search_index import SearchIndex

    search_index_path = _get_search_index_path()
    store = _get_store()

    if not Path(search_index_path).exists():
        console.print(
            "[yellow]Search index not found. Run [bold]process[/bold] first.[/yellow]"
        )
        raise typer.Exit(1)

    search_index = SearchIndex()
    search_index.load(search_index_path)

    console.print(Panel(f"[bold]Searching:[/bold] {query!r}"))
    results = search_index.search(query, top_k=top_k)

    if not results:
        console.print("[yellow]No results found.[/yellow]")
        return

    meetings = {m.meeting_id: m for m in store.get_all_meetings()}

    table = Table(title=f"Top {len(results)} Results for: {query!r}")
    table.add_column("Score", justify="right", style="green")
    table.add_column("Meeting", style="cyan")
    table.add_column("Excerpt", style="white")

    for result in results:
        meeting = meetings.get(result["meeting_id"])
        title_display = meeting.title if meeting else result["meeting_id"]
        excerpt = result["text"]
        if len(excerpt) > 150:
            excerpt = excerpt[:147] + "..."
        table.add_row(f"{result['score']:.4f}", title_display, excerpt)

    console.print(table)


@app.command()
def listen(
    directory: Optional[Path] = typer.Argument(
        None,
        help="Directory to watch (default: LISTEN/ at the project root)",
    ),
) -> None:
    """
    Watch a directory for new audio files and process them automatically.

    Any MP3 (or other supported audio) file dropped into the directory is
    transcribed and summarized once its write is confirmed complete. Results
    land in the same outputs/, transcriptions/, and SQLite store as the
    process command.

    Press Ctrl+C to stop.
    """
    from src.watcher import watch as _watch

    project_root = Path(__file__).parent.parent
    settings = _load_settings()
    configured = settings.get("listen", {}).get("directory", "LISTEN")
    listen_dir = directory or (project_root / configured)
    listen_dir.mkdir(parents=True, exist_ok=True)

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s  %(levelname)-8s  %(message)s",
        datefmt="%H:%M:%S",
    )

    console.print(
        Panel(
            f"[bold]Listening:[/bold] {listen_dir}\n\n"
            "[dim]Drop audio files here — they will be transcribed and summarized "
            "automatically once each write completes.\n"
            "Supported: .mp3  .m4a  .wav  .webm  .ogg  .mp4\n"
            "Press [bold]Ctrl+C[/bold] to stop.[/dim]"
        )
    )
    _watch(listen_dir)
    console.print("[yellow]Listener stopped.[/yellow]")


if __name__ == "__main__":
    app()
