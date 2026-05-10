DROP AUDIO FILES HERE
=====================

Any MP3 (or M4A, WAV, WebM, OGG, MP4) file placed in this directory is
automatically transcribed and summarized by the MeetIQ pipeline.

Processing is triggered only once the file write is confirmed complete, so
copying large files over a network or slow drive is safe.

Results are written to:
  ../transcriptions/   — raw transcript (.txt)
  ../outputs/          — summary report (.md and .json)
  ../meetiq.db — SQLite record

Start the listener:
  python -m src.cli listen
