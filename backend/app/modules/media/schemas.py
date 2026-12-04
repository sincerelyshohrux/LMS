import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

MediaPurposeLiteral = Literal[
    "lesson_video",
    "lesson_material",
    "assignment_attachment",
    "submission_file",
    "reward_image",
    "certificate_image",
]
MediaStatusLiteral = Literal["pending", "ready", "failed"]
VideoStatusLiteral = Literal["queued", "processing", "done", "failed"]


class UploadCreate(BaseModel):
    filename: str = Field(min_length=1, max_length=255)
    mime_type: str = Field(min_length=3, max_length=127)
    size: int = Field(gt=0)
    purpose: MediaPurposeLiteral

    @field_validator("filename")
    @classmethod
    def _clean_name(cls, value: str) -> str:
        # Keep only the base name, without control characters; it is display text only.
        name = value.replace("\\", "/").rsplit("/", 1)[-1]
        name = "".join(ch for ch in name if ch.isprintable()).strip()
        if not name:
            raise ValueError("Invalid file name")
        return name

    @field_validator("mime_type")
    @classmethod
    def _lower(cls, value: str) -> str:
        return value.strip().lower()


class MediaOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    original_name: str
    mime_type: str
    size: int
    purpose: MediaPurposeLiteral
    status: MediaStatusLiteral
    created_at: datetime
    # Lesson videos only.
    video_status: VideoStatusLiteral | None = None
    duration_seconds: float | None = None


class UploadPart(BaseModel):
    part_number: int
    url: str


class UploadInstructions(BaseModel):
    """How the browser sends the bytes: one PUT, or one PUT per part (multipart)."""

    method: Literal["put", "multipart"]
    url: str | None = None
    headers: dict[str, str] = {}
    part_size: int | None = None
    parts: list[UploadPart] = []
    expires_at: datetime


class UploadCreated(BaseModel):
    media: MediaOut
    upload: UploadInstructions


class CompletedPart(BaseModel):
    part_number: int = Field(ge=1, le=10_000)
    etag: str = Field(min_length=1, max_length=200)


class UploadComplete(BaseModel):
    parts: list[CompletedPart] = Field(default_factory=list, max_length=10_000)


class SignedUrl(BaseModel):
    url: str
    expires_at: datetime


class Playback(BaseModel):
    """What the player needs. `hls` is set once processing is done; until then (or if the
    browser cannot play HLS) the original file at `url` plays."""

    url: str
    expires_at: datetime
    hls: str | None
    poster_url: str | None
    duration_seconds: float | None
    video_status: VideoStatusLiteral | None


class LessonMedia(BaseModel):
    video: MediaOut | None
    materials: list[MediaOut]


class LessonVideoIn(BaseModel):
    media_id: uuid.UUID | None


class LessonMaterialIn(BaseModel):
    media_id: uuid.UUID
