"""
Streamlit dashboard for MeetIQ.

Run with:
    streamlit run src/dashboard/streamlit_app.py
"""

import hashlib
import json
import logging
import os
import sys
import threading
import traceback
from datetime import datetime, timezone
from pathlib import Path

project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

import requests
import streamlit as st
import streamlit.components.v1 as _stc
import yaml

st.set_page_config(
    page_title="MeetIQ",
    page_icon="🎙️",
    layout="wide",
)

# ---------------------------------------------------------------------------
# Paths & constants
# ---------------------------------------------------------------------------

SETTINGS_PATH = project_root / "config" / "settings.yml"
OUTPUTS_DIR   = project_root / "outputs"
OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)

# ---------------------------------------------------------------------------
# Settings helpers
# ---------------------------------------------------------------------------

def load_settings() -> dict:
    if SETTINGS_PATH.exists():
        with open(SETTINGS_PATH, encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
    return {}


def save_settings(settings: dict) -> None:
    with open(SETTINGS_PATH, "w", encoding="utf-8") as f:
        yaml.dump(settings, f, default_flow_style=False, allow_unicode=True)


# ---------------------------------------------------------------------------
# Cached resources
# ---------------------------------------------------------------------------

@st.cache_resource
def get_store():
    from src.storage.sqlite_store import SQLiteStore
    cfg     = load_settings()
    db_path = os.getenv("DB_PATH", cfg.get("storage", {}).get("db_path", "meetiq.db"))
    return SQLiteStore(db_path=str(project_root / db_path))


def get_llm():
    from src.llm.openai_compatible_client import OpenAICompatibleClient
    cfg = load_settings().get("llm", {}).get("openai_compatible", {})
    return OpenAICompatibleClient(
        base_url=os.getenv("OPENAI_BASE_URL", cfg.get("base_url", "http://localhost:1234/v1")),
        api_key=os.getenv("OPENAI_API_KEY",  cfg.get("api_key",  "not-needed-for-local")),
        model=os.getenv("OPENAI_MODEL",       cfg.get("model",    "local-model")),
        temperature=float(cfg.get("temperature", 0.1)),
        max_tokens=int(cfg.get("max_tokens", 2048)),
        timeout=int(cfg.get("timeout", 120)),
    )


@st.cache_resource
def get_search_index(index_path: str):
    from src.storage.search_index import SearchIndex
    idx = SearchIndex()
    if Path(index_path).exists():
        idx.load(index_path)
    return idx


def _search_index_path() -> str:
    cfg = load_settings()
    rel = cfg.get("storage", {}).get("search_index_path", "search_index.pkl")
    return str(project_root / rel)


def _transcriptions_dir() -> Path:
    cfg = load_settings().get("transcription", {})
    d   = project_root / cfg.get("transcriptions_dir", "transcriptions")
    d.mkdir(parents=True, exist_ok=True)
    return d


def _recordings_dir() -> Path:
    cfg = load_settings().get("transcription", {})
    d   = project_root / cfg.get("recordings_dir", "recordings")
    d.mkdir(parents=True, exist_ok=True)
    return d


def _meeting_id(source_file: str) -> str:
    return hashlib.md5(Path(source_file).stem.encode()).hexdigest()[:12]


@st.cache_resource
def _start_listen_watcher() -> tuple[threading.Thread, threading.Event]:
    """Start the LISTEN directory watcher once per Streamlit server process."""
    from src.watcher import watch as _watch

    cfg = load_settings()
    listen_dir_name = cfg.get("listen", {}).get("directory", "LISTEN")
    listen_dir = project_root / listen_dir_name
    listen_dir.mkdir(parents=True, exist_ok=True)

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
        datefmt="%H:%M:%S",
    )

    stop_event = threading.Event()
    thread = threading.Thread(
        target=_watch,
        args=(listen_dir, stop_event),
        daemon=True,
        name="listen-watcher",
    )
    thread.start()
    return thread, stop_event


def _reload_store():
    get_store.clear()


def _copy_button(text: str, label: str = "📋 Copy") -> None:
    """Render a clipboard copy button inside a minimal iframe component."""
    safe = json.dumps(text)
    _stc.html(f"""<!DOCTYPE html>
<html><head><style>
* {{ margin: 0; padding: 0; box-sizing: border-box; }}
body {{ background: transparent; font-family: sans-serif; }}
button {{
    height: 38px; padding: 0 14px; border-radius: 6px;
    border: 1px solid rgba(128,128,128,0.35);
    background: transparent; cursor: pointer;
    font-size: 14px; white-space: nowrap;
}}
@media (prefers-color-scheme: light) {{
    button {{ color: #31333f; border-color: rgba(49,51,63,0.3); }}
}}
@media (prefers-color-scheme: dark) {{
    button {{ color: #fafafa; border-color: rgba(250,250,250,0.25); }}
}}
</style></head>
<body>
<script>
function cp(btn) {{
    var t = {safe}, orig = btn.textContent;
    function ok() {{ btn.textContent = '✓ Copied!'; setTimeout(function() {{ btn.textContent = orig; }}, 2000); }}
    function fb() {{
        var a = document.createElement('textarea');
        a.value = t; a.style.cssText = 'position:fixed;opacity:0';
        document.body.appendChild(a); a.select();
        document.execCommand('copy'); document.body.removeChild(a); ok();
    }}
    navigator.clipboard ? navigator.clipboard.writeText(t).then(ok).catch(fb) : fb();
}}
</script>
<button onclick="cp(this)">{label}</button>
</body></html>""", height=40)


def _do_summarize_and_store(text: str, source_label: str) -> None:
    """Summarize transcript text and store the result. Runs inside the queue worker."""
    from src.chunking import chunk_text
    from src.extraction.summarizer import Summarizer
    from src.models import MeetingMetadata, TranscriptChunk
    from src.reporting.markdown_reporter import MarkdownReporter
    from src.storage.search_index import SearchIndex

    store    = get_store()
    cfg      = load_settings()
    llm      = get_llm()
    record   = Summarizer(llm).summarize(text, source_label)
    mid      = _meeting_id(source_label)
    idx_path = _search_index_path()

    store.save_meeting_metadata(MeetingMetadata(
        meeting_id=mid,
        title=record.meeting_title,
        source_file=source_label,
        date=record.meeting_date,
        ingested_at=datetime.now(timezone.utc).isoformat(),
    ))
    store.save_record(record)

    search_index = SearchIndex()
    if Path(idx_path).exists():
        search_index.load(idx_path)
    chunk_cfg = cfg.get("chunking", {})
    chunks = [
        TranscriptChunk(chunk_id=f"{mid}_{j}", meeting_id=mid, text=c, chunk_index=j)
        for j, c in enumerate(chunk_text(
            text,
            chunk_size=chunk_cfg.get("chunk_size", 500),
            overlap=chunk_cfg.get("overlap", 50),
        ))
    ]
    if chunks:
        search_index.add_chunks(chunks)
        search_index.save(idx_path)
        get_search_index.clear()

    stem = Path(source_label).stem
    (OUTPUTS_DIR / f"{stem}.md").write_text(
        MarkdownReporter().generate(record), encoding="utf-8"
    )
    _reload_store()


def _summarize_and_store(text: str, source_label: str) -> None:
    """Route summarization through the global processing queue (blocks until done)."""
    from src.processing_queue import get_processing_queue
    get_processing_queue().submit(
        Path(source_label).name,
        _do_summarize_and_store,
        text,
        source_label,
        wait=True,
    )


def _gui_process_audio(
    audio_bytes: bytes,
    orig_filename: str,
    txt_filename: str,
    client,
    transcriptions_dir: Path,
    summarize: bool,
) -> None:
    """Transcribe one uploaded audio file and optionally summarize. Runs inside the queue worker."""
    transcript = client.transcribe(audio_bytes, orig_filename)
    (transcriptions_dir / txt_filename).write_text(transcript, encoding="utf-8")
    if summarize:
        _do_summarize_and_store(transcript, txt_filename)


# ---------------------------------------------------------------------------
# Start background watcher (once per server process)
# ---------------------------------------------------------------------------

_watcher_thread, _watcher_stop = _start_listen_watcher()

# ---------------------------------------------------------------------------
# Load data
# ---------------------------------------------------------------------------

store        = get_store()
all_records  = store.get_all_records()
all_meetings = store.get_all_meetings()

# ---------------------------------------------------------------------------
# Header
# ---------------------------------------------------------------------------

cfg = load_settings()
_listen_dir_name = cfg.get("listen", {}).get("directory", "LISTEN")
_watcher_alive = _watcher_thread.is_alive()

# Inject "MeetIQ" label to the left of the top-level tab bar.
# The :not() selector excludes nested tablists (e.g. inside Settings sub-tabs).
st.markdown("""
<style>
.block-container { padding-top: calc(2.875rem + 10px) !important; }

/* Apply only to the top-level tablist.
   A tablist inside exactly ONE stTabs = top-level.
   A tablist inside TWO or more stTabs = nested (Transcript/Summary/JSON, Settings sub-tabs).
   The :not() excludes any tablist that has two ancestor stTabs elements. */
[data-testid="stTabs"] [role="tablist"]:not([data-testid="stTabs"] [data-testid="stTabs"] [role="tablist"])::before {
    content: "MeetIQ";
    font-size: 0.875rem;
    font-weight: 600;
    letter-spacing: 0.02em;
    white-space: nowrap;
    padding-right: 1.5rem;
    padding-bottom: 0.6rem;
    flex-shrink: 0;
    cursor: default;
    user-select: none;
    align-self: flex-end;
}
</style>
""", unsafe_allow_html=True)

# ---------------------------------------------------------------------------
# Queue status banner (refreshes on every user interaction)
# ---------------------------------------------------------------------------

from src.processing_queue import get_processing_queue as _get_pq
_pq = _get_pq()
_pq_current = _pq.current
_pq_pending = _pq.pending
if _pq_current or _pq_pending:
    _parts = []
    if _pq_current:
        _parts.append(f"⏳ Processing: **{_pq_current}**")
    if _pq_pending:
        _n = len(_pq_pending)
        _parts.append(f"{_n} item{'s' if _n > 1 else ''} waiting: {', '.join(_pq_pending)}")
    st.info("  ·  ".join(_parts))

# ---------------------------------------------------------------------------
# Tab navigation (always visible)
# ---------------------------------------------------------------------------

tab_meetings, tab_process, tab_search, tab_settings = st.tabs([
    "Meetings",
    "Process Audio",
    "Search",
    "Settings",
])

# ===========================================================================
# Tab: Meetings
# ===========================================================================

with tab_meetings:
    # Nav-list styling: radio options as sidebar nav rows, accessible in light + dark themes
    st.markdown("""
    <style>
    div[data-testid="stRadio"] > label { display: none; }

    div[data-testid="stRadio"] div[role="radiogroup"] {
        display: flex;
        flex-direction: column;
        gap: 2px;
    }

    div[data-testid="stRadio"] div[role="radiogroup"] > label {
        display: flex;
        align-items: center;
        padding: 7px 10px;
        border-radius: 5px;
        border-left: 3px solid transparent;
        font-size: 0.83rem;
        line-height: 1.35;
        cursor: pointer;
        transition: background 0.1s ease, border-color 0.1s ease;
    }

    /* Zero out the space from the hidden radio circle */
    div[data-testid="stRadio"] div[role="radiogroup"] > label > div:first-child {
        display: none;
    }

    /* Text node: flush-left, truncate long filenames with ellipsis */
    div[data-testid="stRadio"] div[role="radiogroup"] > label > div:last-child {
        flex: 1;
        min-width: 0;
        overflow: hidden;
        text-overflow: ellipsis;
        white-space: nowrap;
    }

    /* Hover — theme-neutral semi-transparent tint */
    div[data-testid="stRadio"] div[role="radiogroup"] > label:hover {
        background: rgba(100, 116, 139, 0.1);
    }

    /* Selected — neutral slate border + weight; no color-only indicator */
    div[data-testid="stRadio"] div[role="radiogroup"] > label:has(input:checked) {
        background: rgba(100, 116, 139, 0.13);
        border-left-color: #64748b;
        font-weight: 600;
    }
    </style>
    """, unsafe_allow_html=True)

    if not all_records:
        st.info("No meetings stored yet. Use **🎙️ Process Audio** to transcribe and summarize your first meeting.")
    else:
        from src.transcript_loader import date_from_stem as _dfs2
        _tc_dir = project_root / load_settings().get("transcription", {}).get("transcriptions_dir", "transcriptions")

        # Unsorted base index (title lookup, insertion order preserved)
        _mtg_index = {Path(r.source_file).stem: r for r in all_records}

        _SORT_OPTIONS = ["Filename A → Z", "Filename Z → A", "Most Recent", "Oldest First", "Title A → Z"]

        def _sort_stems(stems: list[str], mode: str) -> list[str]:
            def _date_key(s: str):
                # YYYYMMDD prefix → sortable int; no prefix → 0 (groups at oldest end)
                import re as _re
                m = _re.match(r"^(\d{8})", s)
                return int(m.group(1)) if m else 0
            if mode == "Filename A → Z":
                return sorted(stems, key=str.lower)
            if mode == "Filename Z → A":
                return sorted(stems, key=str.lower, reverse=True)
            if mode == "Most Recent":
                return sorted(stems, key=_date_key, reverse=True)
            if mode == "Oldest First":
                return sorted(stems, key=_date_key)
            if mode == "Title A → Z":
                return sorted(stems, key=lambda s: _mtg_index[s].meeting_title.lower())
            return stems

        col_list, col_viewer = st.columns([1, 3], gap="large")

        # ── Left panel: nav list ─────────────────────────────────────────────
        with col_list:
            _sort_mode = st.selectbox(
                "Sort",
                _SORT_OPTIONS,
                index=_SORT_OPTIONS.index("Most Recent"),
                label_visibility="collapsed",
                key="mtg_sort",
            )
            _stems = _sort_stems(list(_mtg_index.keys()), _sort_mode)
            st.caption(f"{len(_stems)} meeting(s)")
            st.divider()
            _selected_stem = st.radio("meeting", _stems, label_visibility="collapsed")

        # ── Right panel: content viewer ──────────────────────────────────────
        with col_viewer:
            _record = _mtg_index[_selected_stem]
            _txt = _tc_dir     / f"{_selected_stem}.txt"
            _md  = OUTPUTS_DIR / f"{_selected_stem}.md"

            # Header row: spacer left, delete button right
            from src.transcript_loader import date_from_stem as _dfs
            _display_date = _dfs(_selected_stem)
            _hcol, _del_col = st.columns([3, 1])

            # Delete — two-step confirmation
            _confirm_key = f"confirm_delete_{_selected_stem}"
            if st.session_state.get(_confirm_key):
                with _del_col:
                    st.warning("Delete this meeting?")
                    _yes, _no = st.columns(2)
                    if _yes.button("Delete", type="primary", use_container_width=True,
                                   key=f"del_yes_{_selected_stem}"):
                        # 1. Remove files
                        for _f in (_txt, _md):
                            if _f.exists():
                                _f.unlink()
                        # 2. Remove DB rows
                        _del_mid = _meeting_id(_selected_stem)
                        get_store().delete_meeting(_del_mid)
                        # 3. Remove from search index
                        _idx_path = _search_index_path()
                        if Path(_idx_path).exists():
                            from src.storage.search_index import SearchIndex as _SI
                            _idx = _SI()
                            _idx.load(_idx_path)
                            _idx.remove_meeting(_del_mid)
                            _idx.save(_idx_path)
                            get_search_index.clear()
                        # 4. Clear caches and reset selection
                        get_store.clear()
                        st.session_state.pop(_confirm_key, None)
                        st.session_state.pop("mtg_stem", None)
                        st.rerun()
                    if _no.button("Cancel", use_container_width=True,
                                  key=f"del_no_{_selected_stem}"):
                        st.session_state.pop(_confirm_key, None)
                        st.rerun()
            else:
                if _del_col.button("Delete meeting", use_container_width=True,
                                   key=f"del_start_{_selected_stem}"):
                    st.session_state[_confirm_key] = True
                    st.rerun()

            _tab_s, _tab_t = st.tabs(["Summary", "Transcript"])

            with _tab_s:
                _md_text = _md.read_text(encoding="utf-8") if _md.exists() else None
                _can_regen = _txt.exists()

                _btns_col, _meta_col = st.columns([3, 4], gap="small")
                with _btns_col:
                    _dl_col, _cp_col, _regen_col = st.columns(3, gap="small")
                    with _dl_col:
                        if _md_text:
                            st.download_button(
                                "Download .md", data=_md_text.encode("utf-8"),
                                file_name=_md.name, mime="text/markdown",
                                use_container_width=True,
                            )
                    with _cp_col:
                        if _md_text:
                            _copy_button(_md_text)
                    with _regen_col:
                        if st.button(
                            "↺ Re-generate",
                            disabled=not _can_regen,
                            help="Re-summarize using the saved transcript" if _can_regen else "No transcript file found for this meeting",
                            key=f"regen_{_selected_stem}",
                            use_container_width=True,
                        ):
                            with st.spinner("Re-generating summary…"):
                                try:
                                    _summarize_and_store(
                                        _txt.read_text(encoding="utf-8"),
                                        _record.source_file,
                                    )
                                    st.rerun()
                                except Exception as _exc:
                                    st.error(f"Re-generation failed: {_exc}")
                with _meta_col:
                    st.markdown(
                        f"**Date:** {_record.meeting_date} &nbsp;&nbsp; "
                        f"**Source:** `{_record.source_file}`"
                    )

                if _md_text:
                    st.markdown(_md_text)
                else:
                    st.markdown(f"**Summary**\n\n{_record.summary}")
                    if _record.key_points:
                        st.markdown("**Key Points**")
                        for _pt in _record.key_points:
                            st.markdown(f"- {_pt}")

            with _tab_t:
                if _txt.exists():
                    _txt_text = _txt.read_text(encoding="utf-8")
                    _ta_key = f"ta_transcript_{_selected_stem}"
                    _tbtns_col, _ = st.columns([3, 4], gap="small")
                    with _tbtns_col:
                        _tdl_col, _tcp_col, _tsave_col = st.columns(3, gap="small")
                        with _tdl_col:
                            st.download_button(
                                "Download .txt", data=_txt_text.encode("utf-8"),
                                file_name=_txt.name, mime="text/plain",
                                use_container_width=True,
                            )
                        with _tcp_col:
                            _copy_button(_txt_text)
                        with _tsave_col:
                            if st.button(
                                "💾 Save",
                                key=f"save_t_{_selected_stem}",
                                help="Save edits back to the transcript file",
                                use_container_width=True,
                            ):
                                _edited = st.session_state.get(_ta_key, _txt_text)
                                _txt.write_text(_edited, encoding="utf-8")
                                st.success("Transcript saved.")
                    st.text_area(
                        "transcript", value=_txt_text,
                        height=580, label_visibility="collapsed",
                        key=_ta_key,
                    )
                else:
                    st.info("No transcript file on disk for this meeting.")

# ===========================================================================
# Tab: Process Audio
# ===========================================================================

with tab_process:
    cfg    = load_settings()
    tc_cfg = cfg.get("transcription", {})
    mode   = tc_cfg.get("mode", "local")
    wh_cfg = tc_cfg.get("whisper", {})
    lw_cfg = tc_cfg.get("local_whisper", {})

    LANGUAGE_OPTIONS = ["", "en", "es", "fr", "de", "it", "pt", "zh", "ja", "ko",
                        "ru", "ar", "hi", "nl", "pl", "sv", "tr", "vi", "id", "th"]
    LANGUAGE_LABELS  = {"": "Auto-detect", "en": "English", "es": "Spanish", "fr": "French",
                        "de": "German", "it": "Italian", "pt": "Portuguese", "zh": "Chinese",
                        "ja": "Japanese", "ko": "Korean", "ru": "Russian", "ar": "Arabic",
                        "hi": "Hindi", "nl": "Dutch", "pl": "Polish", "sv": "Swedish",
                        "tr": "Turkish", "vi": "Vietnamese", "id": "Indonesian", "th": "Thai"}

    from src.transcription.local_whisper_client import AVAILABLE_MODELS, LocalWhisperClient
    from src.transcription.whisper_client import WhisperClient

    if mode == "local":
        st.subheader("Process Audio — Local Whisper CLI")
        cli_ok, cli_msg = LocalWhisperClient.check()
        if cli_ok:
            st.success(f"✓ {cli_msg}   Model: {lw_cfg.get('model', 'base')}")
        else:
            st.error(f"{cli_msg}\n\nSwitch to API mode in ⚙️ Settings, or: `pip install openai-whisper`")
    else:
        st.subheader("Process Audio — Whisper API")
        if not wh_cfg.get("api_key", "").strip():
            st.warning("No Whisper API key configured. Go to ⚙️ Settings → Whisper.")

    sub_upload, sub_text, sub_history = st.tabs(["Upload Audio", "Paste / Upload Text", "History"])

    # ── Upload Audio ──────────────────────────────────────────────────────────
    with sub_upload:
        st.markdown("Upload one or more audio files to transcribe and summarize.")

        uploaded_files = st.file_uploader(
            "Audio files (MP3, M4A, WAV, WebM, OGG, MP4)",
            type=["mp3", "m4a", "wav", "webm", "ogg", "mp4", "mpeg", "mpga"],
            accept_multiple_files=True,
            key="audio_uploader",
        )

        col_lang, col_task, col_model = st.columns(3)
        with col_lang:
            default_lang  = (lw_cfg if mode == "local" else wh_cfg).get("language", "")
            lang_idx      = LANGUAGE_OPTIONS.index(default_lang) if default_lang in LANGUAGE_OPTIONS else 0
            override_lang = st.selectbox("Language", LANGUAGE_OPTIONS, index=lang_idx,
                                         format_func=lambda k: LANGUAGE_LABELS.get(k, k), key="lang_sel")
        with col_task:
            if mode == "local":
                override_task = st.selectbox("Task", ["transcribe", "translate"],
                                              index=0 if lw_cfg.get("task", "transcribe") == "transcribe" else 1,
                                              key="task_sel")
            else:
                override_task = "transcribe"
                st.selectbox("Task", ["transcribe"], disabled=True, key="task_sel_dis")
        with col_model:
            if mode == "local":
                saved_lm       = lw_cfg.get("model", "base")
                override_model = st.selectbox("Model", AVAILABLE_MODELS,
                                               index=AVAILABLE_MODELS.index(saved_lm) if saved_lm in AVAILABLE_MODELS else 2,
                                               key="model_sel")
            else:
                override_model = None
                st.text_input("Model", value=wh_cfg.get("model", "whisper-1"), disabled=True, key="model_dis")

        summarize_after = st.checkbox("Summarize immediately after transcription", value=True, key="summarize_chk")

        if mode == "local":
            ready = LocalWhisperClient.check()[0] and bool(uploaded_files)
        else:
            ready = bool(wh_cfg.get("api_key", "").strip()) and bool(uploaded_files)

        if st.button("▶ Transcribe", type="primary", disabled=not ready, key="transcribe_btn"):
            from src.processing_queue import get_processing_queue
            recordings_dir     = _recordings_dir()
            transcriptions_dir = _transcriptions_dir()

            if mode == "local":
                client = LocalWhisperClient(
                    model=override_model or lw_cfg.get("model", "base"),
                    language=override_lang,
                    device=lw_cfg.get("device", "cpu"),
                    task=override_task,
                    threads=int(lw_cfg.get("threads", 0)),
                )
            else:
                client = WhisperClient(
                    base_url=wh_cfg.get("base_url", "https://api.openai.com/v1"),
                    api_key=wh_cfg.get("api_key", ""),
                    model=wh_cfg.get("model", "whisper-1"),
                    language=override_lang,
                    timeout=int(wh_cfg.get("timeout", 300)),
                )

            results, errors = [], []

            for uf in uploaded_files:
                audio_bytes    = uf.read()
                ts             = datetime.now().strftime("%Y%m%d%H%M%S")
                audio_filename = f"{ts}_{uf.name}"
                txt_filename   = f"{ts}_{Path(uf.name).stem}.txt"

                # Save audio to disk before queuing so it is never lost.
                (recordings_dir / audio_filename).write_bytes(audio_bytes)

                with st.spinner(f"Processing {uf.name} (waiting for queue…)"):
                    try:
                        get_processing_queue().submit(
                            uf.name,
                            _gui_process_audio,
                            audio_bytes, uf.name, txt_filename,
                            client, transcriptions_dir, summarize_after,
                            wait=True,
                        )
                        txt_path = transcriptions_dir / txt_filename
                        results.append({
                            "filename": txt_filename,
                            "transcript": txt_path.read_text(encoding="utf-8") if txt_path.exists() else "",
                        })
                    except Exception as exc:
                        errors.append((uf.name, str(exc)))

            if errors:
                for fname, msg in errors:
                    st.error(f"**{fname}** failed: {msg}")

            if results:
                if summarize_after:
                    st.success(f"Processed {len(results)} file(s).")
                    st.rerun()
                else:
                    for r in results:
                        with st.expander(f"📄 {r['filename']}"):
                            st.text_area("Transcript", value=r["transcript"], height=250,
                                         key=f"ta_{r['filename']}")
                            st.download_button("⬇ Download .txt",
                                               data=r["transcript"].encode("utf-8"),
                                               file_name=r["filename"], mime="text/plain",
                                               key=f"dl_{r['filename']}")

    # ── Paste / Upload Text ───────────────────────────────────────────────────
    with sub_text:
        st.markdown("Upload a `.txt` transcript or paste text to summarize and store directly.")

        uploaded_txt = st.file_uploader("Upload .txt file", type=["txt"], key="txt_uploader")
        paste_name   = st.text_input("Filename stem (used as the meeting ID)",
                                     placeholder="my_meeting_2026_05_04", key="paste_name")
        paste_text   = st.text_area("Or paste transcript text here", height=300, key="paste_body")

        if st.button("▶ Summarize & Store", type="primary", key="paste_btn"):
            name = text = None
            if uploaded_txt:
                name = Path(uploaded_txt.name).stem
                text = uploaded_txt.read().decode("utf-8")
            elif paste_text.strip() and paste_name.strip():
                name = paste_name.strip().replace(" ", "_")
                text = paste_text.strip()
            else:
                st.error("Provide a .txt file OR paste text with a filename stem.")

            if name and text:
                with st.spinner("Summarizing…"):
                    try:
                        _summarize_and_store(text, f"{name}.txt")
                        st.success(f"Stored: **{name}**")
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Failed: {exc}")
                        with st.expander("Traceback"):
                            st.code(traceback.format_exc())

    # ── History ───────────────────────────────────────────────────────────────
    with sub_history:
        transcriptions_dir = _transcriptions_dir()
        txt_files = sorted(transcriptions_dir.glob("*.txt"), reverse=True)

        if not txt_files:
            st.info("No transcription files yet. Upload audio above to get started.")
        else:
            st.caption(f"{len(txt_files)} transcription file(s) in `transcriptions/`")
            for f in txt_files:
                with st.expander(f"📄 {f.name}"):
                    text = f.read_text(encoding="utf-8")
                    st.text_area("Content", value=text, height=200, key=f"hist_{f.name}")
                    col1, col2, col3 = st.columns(3)
                    col1.download_button("⬇ Download", data=text.encode("utf-8"),
                                         file_name=f.name, mime="text/plain",
                                         key=f"hisdl_{f.name}")
                    if col2.button("📊 Summarize & Store", key=f"hissumm_{f.name}"):
                        with st.spinner("Summarizing…"):
                            try:
                                _summarize_and_store(text, f.name)
                                st.success("Stored.")
                                st.rerun()
                            except Exception as exc:
                                st.error(str(exc))
                    if col3.button("🗑 Delete", key=f"hisdel_{f.name}", type="secondary"):
                        f.unlink()
                        st.rerun()

# ===========================================================================
# Tab: Search
# ===========================================================================

with tab_search:
    idx_path = _search_index_path()

    if not Path(idx_path).exists():
        st.info("No search index yet. Process some meetings first — the index is built automatically.")
    else:
        meetings_map = {m.meeting_id: m for m in all_meetings}
        idx          = get_search_index(idx_path)

        query = st.text_input("Search query", placeholder="e.g. project update, next steps", key="search_q")
        top_k = st.slider("Max results", 1, 20, 5, key="search_k")

        if query:
            results = idx.search(query, top_k=top_k)
            if results:
                st.success(f"{len(results)} result(s) for **{query!r}**")
                for i, res in enumerate(results):
                    m    = meetings_map.get(res["meeting_id"])
                    name = m.title if m else res["meeting_id"]
                    with st.expander(f"#{i + 1}  {name}  — score {res['score']:.4f}"):
                        st.write(res["text"][:500])
            else:
                st.warning(f"No results for '{query}'. Try different keywords.")

# ===========================================================================
# Tab: Settings
# ===========================================================================

with tab_settings:
    settings = load_settings()
    llm_cfg  = settings.get("llm", {}).get("openai_compatible", {})

    tab_llm, tab_whisper, tab_storage, tab_prompts = st.tabs(["🤖 LLM", "🎙️ Whisper", "🗄️ Storage", "📝 Prompts"])

    # ── LLM ───────────────────────────────────────────────────────────────────
    with tab_llm:
        st.subheader("LLM Connection")
        base_url    = st.text_input("Base URL",  value=llm_cfg.get("base_url", "http://localhost:1234/v1"), key="s_base_url")
        api_key     = st.text_input("API Key",   value=llm_cfg.get("api_key", ""), type="password", key="s_api_key")
        model       = st.text_input("Model",     value=llm_cfg.get("model", "local-model"), key="s_model")
        col_t, col_m, col_to = st.columns(3)
        temperature = col_t.slider("Temperature", 0.0, 2.0, float(llm_cfg.get("temperature", 0.1)), 0.05, key="s_temp")
        max_tokens  = col_m.number_input("Max Tokens", 256, 32768, int(llm_cfg.get("max_tokens", 2048)), 256, key="s_maxtok")
        timeout_s   = col_to.number_input("Timeout (s)", 10, 600, int(llm_cfg.get("timeout", 120)), 10, key="s_timeout")

        col_test, col_save = st.columns(2)
        with col_test:
            if st.button("🔌 Test Connection", use_container_width=True, key="llm_test"):
                with st.spinner("Testing…"):
                    try:
                        resp = requests.get(
                            f"{base_url.rstrip('/')}/models",
                            headers={"Authorization": f"Bearer {api_key or 'x'}"},
                            timeout=10,
                        )
                        if resp.status_code == 200:
                            ids = [m.get("id") for m in resp.json().get("data", [])]
                            st.success(f"Connected. Models: {', '.join(ids[:5]) or 'n/a'}")
                        else:
                            st.error(f"HTTP {resp.status_code}: {resp.text[:200]}")
                    except Exception as exc:
                        st.error(str(exc))
        with col_save:
            if st.button("💾 Save LLM Settings", type="primary", use_container_width=True, key="llm_save"):
                settings["llm"] = {
                    "mode": "openai_compatible",
                    "openai_compatible": {
                        "base_url": base_url, "api_key": api_key or "not-needed-for-local",
                        "model": model, "temperature": temperature,
                        "max_tokens": int(max_tokens), "timeout": int(timeout_s),
                    },
                }
                save_settings(settings)
                st.success("LLM settings saved.")

    # ── Whisper ───────────────────────────────────────────────────────────────
    with tab_whisper:
        from src.transcription.local_whisper_client import AVAILABLE_MODELS as WH_MODELS, LocalWhisperClient as LWC

        WH_LANG_OPTIONS = ["", "en", "es", "fr", "de", "it", "pt", "zh", "ja", "ko",
                           "ru", "ar", "hi", "nl", "pl", "sv", "tr", "vi", "id", "th"]
        WH_LANG_LABELS  = {"": "Auto-detect", "en": "English", "es": "Spanish", "fr": "French",
                           "de": "German", "it": "Italian", "pt": "Portuguese", "zh": "Chinese",
                           "ja": "Japanese", "ko": "Korean", "ru": "Russian", "ar": "Arabic",
                           "hi": "Hindi", "nl": "Dutch", "pl": "Polish", "sv": "Swedish",
                           "tr": "Turkish", "vi": "Vietnamese", "id": "Indonesian", "th": "Thai"}

        tc_cfg = settings.get("transcription", {})
        wh_cfg = tc_cfg.get("whisper", {})
        lw_cfg = tc_cfg.get("local_whisper", {})

        st.subheader("Transcription Mode")
        mode_choice = st.radio("Backend", ["local", "api"],
                               index=0 if tc_cfg.get("mode", "local") == "local" else 1,
                               format_func=lambda m: "Local CLI (openai-whisper)" if m == "local" else "API (OpenAI / compatible server)",
                               horizontal=True, key="wh_mode")
        st.divider()

        if mode_choice == "local":
            st.subheader("Local whisper CLI")
            cli_ok, cli_msg = LWC.check()
            (st.success if cli_ok else st.error)(cli_msg)
            saved_lm    = lw_cfg.get("model", "base")
            local_model = st.selectbox("Model", WH_MODELS,
                                       index=WH_MODELS.index(saved_lm) if saved_lm in WH_MODELS else 2,
                                       key="wh_lm_model")
            col_l, col_d, col_t = st.columns(3)
            saved_lang     = lw_cfg.get("language", "")
            local_language = col_l.selectbox("Language", WH_LANG_OPTIONS,
                                              index=WH_LANG_OPTIONS.index(saved_lang) if saved_lang in WH_LANG_OPTIONS else 0,
                                              format_func=lambda k: WH_LANG_LABELS.get(k, k), key="wh_lm_lang")
            local_device   = col_d.selectbox("Device", ["cpu", "cuda", "mps"],
                                              index=["cpu","cuda","mps"].index(lw_cfg.get("device","cpu")),
                                              key="wh_lm_device")
            local_task     = col_t.selectbox("Task", ["transcribe", "translate"],
                                              index=0 if lw_cfg.get("task","transcribe") == "transcribe" else 1,
                                              key="wh_lm_task")
            local_threads  = st.number_input("CPU threads (0 = auto)", 0, 32,
                                             int(lw_cfg.get("threads", 0)), key="wh_lm_threads")
        else:
            st.subheader("Whisper API")
            wh_base_url = st.text_input("Base URL", value=wh_cfg.get("base_url", "https://api.openai.com/v1"), key="wh_api_url")
            wh_api_key  = st.text_input("API Key",  value=wh_cfg.get("api_key", ""), type="password", key="wh_api_key")
            wh_model    = st.text_input("Model",    value=wh_cfg.get("model", "whisper-1"), key="wh_api_model")
            saved_lang  = wh_cfg.get("language", "")
            wh_language = st.selectbox("Language", WH_LANG_OPTIONS,
                                        index=WH_LANG_OPTIONS.index(saved_lang) if saved_lang in WH_LANG_OPTIONS else 0,
                                        format_func=lambda k: WH_LANG_LABELS.get(k, k), key="wh_api_lang")
            wh_timeout  = st.number_input("Timeout (s)", 30, 600, int(wh_cfg.get("timeout", 300)), 30, key="wh_api_timeout")

        st.divider()
        rec_dir   = st.text_input("Recordings directory",    value=tc_cfg.get("recordings_dir",    "recordings"), key="wh_rec")
        trans_dir = st.text_input("Transcriptions directory", value=tc_cfg.get("transcriptions_dir", "transcriptions"), key="wh_trans")

        if st.button("💾 Save Whisper Settings", type="primary", key="wh_save"):
            new_tc = {"mode": mode_choice, "recordings_dir": rec_dir, "transcriptions_dir": trans_dir}
            if mode_choice == "local":
                new_tc["local_whisper"] = {
                    "model": local_model, "language": local_language,
                    "device": local_device, "task": local_task, "threads": int(local_threads),
                }
                new_tc["whisper"] = wh_cfg
            else:
                new_tc["whisper"] = {
                    "base_url": wh_base_url, "api_key": wh_api_key,
                    "model": wh_model, "language": wh_language, "timeout": int(wh_timeout),
                }
                new_tc["local_whisper"] = lw_cfg
            settings["transcription"] = new_tc
            save_settings(settings)
            st.success("Whisper settings saved.")

    # ── Storage ───────────────────────────────────────────────────────────────
    with tab_storage:
        storage_cfg = settings.get("storage", {})
        st.subheader("File Paths")
        db_path  = st.text_input("SQLite DB filename",    value=storage_cfg.get("db_path", "meetiq.db"), key="st_db")
        idx_path_s = st.text_input("Search index filename", value=storage_cfg.get("search_index_path", "search_index.pkl"), key="st_idx")
        out_dir  = st.text_input("Outputs directory",     value=settings.get("output", {}).get("directory", "outputs"), key="st_out")

        st.subheader("Chunking")
        chunk_cfg  = settings.get("chunking", {})
        chunk_size = st.number_input("Chunk size (words)", 100, 2000, int(chunk_cfg.get("chunk_size", 500)), 50, key="st_chunk")
        overlap    = st.number_input("Overlap (words)",      0,  500, int(chunk_cfg.get("overlap",     50)),  10, key="st_overlap")

        if st.button("💾 Save Storage Settings", type="primary", key="st_save"):
            settings.setdefault("storage", {})["db_path"] = db_path
            settings["storage"]["search_index_path"] = idx_path_s
            settings.setdefault("output", {})["directory"] = out_dir
            settings["chunking"] = {"chunk_size": int(chunk_size), "overlap": int(overlap)}
            save_settings(settings)
            st.success("Storage settings saved.")

        st.divider()
        st.subheader("Current config/settings.yml")
        display = json.loads(json.dumps(load_settings()))
        for key_path in [["llm", "openai_compatible", "api_key"], ["transcription", "whisper", "api_key"]]:
            node = display
            try:
                for part in key_path[:-1]:
                    node = node[part]
                v = node.get(key_path[-1], "")
                if v and v not in ("not-needed-for-local", "not-needed", ""):
                    node[key_path[-1]] = "***"
            except (KeyError, TypeError):
                pass
        st.code(yaml.dump(display, default_flow_style=False), language="yaml")

    # ── Prompts ───────────────────────────────────────────────────────────────
    with tab_prompts:
        PROMPTS_PATH = project_root / "config" / "prompts.yml"

        def _load_prompts_raw() -> dict:
            if PROMPTS_PATH.exists():
                return yaml.safe_load(PROMPTS_PATH.read_text(encoding="utf-8")) or {}
            return {}

        def _save_prompts(data: dict) -> None:
            PROMPTS_PATH.write_text(
                yaml.dump(data, default_flow_style=False, allow_unicode=True),
                encoding="utf-8",
            )

        _DEFAULT_SYSTEM = (
            "# Task: Meeting Minutes Summarization\n\n"
            "You are an expert meeting minutes summarizer, tasked with generating concise and accurate summaries "
            "from meeting transcriptions in Markdown format. Your goal is to distill the key information into a "
            "structured summary suitable for quick review and action tracking.\n\n"
            "## Instructions:\n\n"
            "Your output *must* adhere to the following structure:\n\n"
            "1.  **MEETING SUMMARY:** A single sentence (maximum 20 words) encapsulating the core purpose and outcome of the meeting.\n"
            "2.  **MAIN POINTS:** A numbered list of the most important discussion points, each point limited to a maximum of 15 words. "
            "Prioritize clarity and precision. There is no limit to the number of points.\n"
            "3.  **TAKEAWAYS:** A numbered list of key insights or conclusions drawn from the meeting. Each takeaway should be concise "
            "(maximum 15 words) and actionable where possible. There is no limit to the number of takeaways.\n"
            "4.  **ACTION ITEMS:** A numbered list of specific tasks assigned during the meeting, including who is responsible and any "
            "deadlines mentioned. Be as precise as possible.\n\n"
            "## Constraints:\n\n"
            "*   Output *only* human-readable Markdown. No introductory text or explanations.\n"
            "*   Use numbered lists for all sections (MAIN POINTS, TAKEAWAYS, ACTION ITEMS).\n"
            "*   Avoid repetition of phrases or ideas across different sections.\n"
            "*   Ensure each item in a list starts with unique phrasing to avoid redundancy."
        )
        _DEFAULT_PROMPT = (
            "Summarize the following meeting transcript.\n\n"
            "Transcript:\n{transcript}\n"
        )

        _prompts_data = _load_prompts_raw()
        _summary_cfg  = _prompts_data.get("summary", {})

        st.subheader("Meeting Summarization Prompts")
        st.caption(
            "These prompts are sent to the LLM every time a meeting is processed. "
            "Changes take effect on the next processing run — already-stored meetings are not affected."
        )
        st.divider()

        st.markdown("**System prompt**")
        st.caption("Sets the LLM's role and output constraints. Sent as the `system` message.")
        _new_system = st.text_area(
            "system_prompt",
            value=_summary_cfg.get("system", _DEFAULT_SYSTEM).strip(),
            height=160,
            label_visibility="collapsed",
            key="prompt_system",
        )

        st.markdown("**User prompt template**")
        st.caption("Use `{transcript}` as the placeholder for the meeting transcript text.")
        _new_prompt = st.text_area(
            "user_prompt",
            value=_summary_cfg.get("prompt", _DEFAULT_PROMPT).strip(),
            height=260,
            label_visibility="collapsed",
            key="prompt_user",
        )

        _pcol_save, _pcol_reset, _pcol_spacer = st.columns([1, 1, 4])

        if _pcol_save.button("💾 Save prompts", type="primary", use_container_width=True, key="prompt_save"):
            if "{transcript}" not in _new_prompt:
                st.error("The user prompt must contain `{transcript}` so the transcript text is included.")
            else:
                _prompts_data["summary"] = {"system": _new_system + "\n", "prompt": _new_prompt + "\n"}
                _save_prompts(_prompts_data)
                st.success("Prompts saved to config/prompts.yml.")

        if _pcol_reset.button("↺ Restore defaults", use_container_width=True, key="prompt_reset"):
            _prompts_data["summary"] = {"system": _DEFAULT_SYSTEM + "\n", "prompt": _DEFAULT_PROMPT + "\n"}
            _save_prompts(_prompts_data)
            st.success("Prompts reset to defaults.")
            st.rerun()
