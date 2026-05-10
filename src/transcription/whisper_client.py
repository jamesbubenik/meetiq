"""
Whisper transcription client.

Calls the OpenAI-compatible /audio/transcriptions endpoint using multipart
form upload.  Works with the official OpenAI API (whisper-1) and any local
server that exposes the same endpoint (e.g. faster-whisper-server).
"""

from __future__ import annotations

import requests


class WhisperClient:
    """HTTP client for the OpenAI Whisper transcription endpoint."""

    SUPPORTED_FORMATS = {".mp3", ".mp4", ".mpeg", ".mpga", ".m4a", ".wav", ".webm", ".ogg"}

    def __init__(
        self,
        base_url: str = "https://api.openai.com/v1",
        api_key: str = "",
        model: str = "whisper-1",
        language: str = "",
        timeout: int = 300,
    ):
        self.base_url = base_url.rstrip("/")
        self.api_key  = api_key
        self.model    = model
        self.language = language
        self.timeout  = timeout

    def transcribe(self, audio_bytes: bytes, filename: str) -> str:
        """
        Transcribe audio bytes and return the plain-text transcript.

        Args:
            audio_bytes: Raw audio file content.
            filename:    Original filename including extension (used for MIME sniffing).

        Returns:
            Transcribed text string.

        Raises:
            ValueError: If the API key is missing for OpenAI.
            requests.HTTPError: On non-2xx responses.
            requests.ConnectionError: If the server is unreachable.
        """
        url = f"{self.base_url}/audio/transcriptions"

        if not self.api_key and "openai.com" in self.base_url:
            raise ValueError(
                "An OpenAI API key is required for Whisper transcription. "
                "Add it in Settings → Transcription."
            )

        headers = {"Authorization": f"Bearer {self.api_key or 'not-needed'}"}

        mime = self._mime_for(filename)
        files  = {"file": (filename, audio_bytes, mime)}
        data   = {"model": self.model, "response_format": "text"}
        if self.language:
            data["language"] = self.language

        try:
            resp = requests.post(
                url,
                headers=headers,
                files=files,
                data=data,
                timeout=self.timeout,
            )
            resp.raise_for_status()
        except requests.exceptions.ConnectionError as exc:
            raise ConnectionError(
                f"Cannot reach Whisper endpoint at {self.base_url}. "
                "Check the URL in Settings → Transcription."
            ) from exc

        return resp.text.strip()

    @staticmethod
    def _mime_for(filename: str) -> str:
        ext = filename.rsplit(".", 1)[-1].lower()
        return {
            "mp3":  "audio/mpeg",
            "mp4":  "audio/mp4",
            "mpeg": "audio/mpeg",
            "mpga": "audio/mpeg",
            "m4a":  "audio/mp4",
            "wav":  "audio/wav",
            "webm": "audio/webm",
            "ogg":  "audio/ogg",
        }.get(ext, "application/octet-stream")
