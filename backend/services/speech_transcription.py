from datetime import datetime, timezone
from typing import Optional

from backend.models import GeneralInterviewMediaMetadata, GeneralInterviewTranscriptionResponse


class SpeechTranscriptionError(Exception):
    def __init__(self, code: str, message: str, status_code: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


class SpeechTranscriptionService:
    allowed_content_types = {
        "audio/webm",
        "audio/wav",
        "audio/x-wav",
        "audio/mpeg",
        "audio/mp4",
        "video/webm",
        "video/mp4",
    }
    max_upload_bytes = 25 * 1024 * 1024
    max_duration_seconds = 20 * 60

    def validate(self, *, content_type: str, size_bytes: int, duration_seconds: Optional[float]) -> None:
        normalized = (content_type or "").split(";")[0].strip().lower()
        if normalized not in self.allowed_content_types:
            raise SpeechTranscriptionError("UNSUPPORTED_MEDIA_TYPE", "This recording format is not supported.", 415)
        if size_bytes <= 0:
            raise SpeechTranscriptionError("EMPTY_MEDIA", "The recording is empty.", 400)
        if size_bytes > self.max_upload_bytes:
            raise SpeechTranscriptionError("MEDIA_TOO_LARGE", "The recording is too large for transcription.", 413)
        if duration_seconds is not None and duration_seconds > self.max_duration_seconds:
            raise SpeechTranscriptionError("MEDIA_TOO_LONG", "The recording is longer than the supported limit.", 413)

    async def transcribe(
        self,
        *,
        file_path: str,
        filename: str,
        content_type: str,
        size_bytes: int,
        duration_seconds: Optional[float],
        media_kind: str,
        recording_saved: bool,
    ) -> GeneralInterviewTranscriptionResponse:
        self.validate(content_type=content_type, size_bytes=size_bytes, duration_seconds=duration_seconds)
        media_kind = "VIDEO" if (media_kind or "").upper() == "VIDEO" else "AUDIO"
        metadata = GeneralInterviewMediaMetadata(
            media_kind=media_kind,
            mime_type=(content_type or "").split(";")[0].strip().lower(),
            size_bytes=size_bytes,
            duration_seconds=duration_seconds,
            recording_saved=False,
            transcription_status="UNAVAILABLE",
            created_at=datetime.now(timezone.utc),
        )
        return GeneralInterviewTranscriptionResponse(
            transcript="",
            transcription_status="UNAVAILABLE",
            message="Automatic transcription is not configured. Review the recording and enter the transcript manually.",
            media_metadata=metadata,
        )
