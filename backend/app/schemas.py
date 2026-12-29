from datetime import datetime, timezone
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator

from . import config

AccessLevel = Literal["owner", "editor", "viewer"]

# SQLite returns naive datetimes; they are always UTC, so mark them as such for the client.
UTCDateTime = Annotated[datetime, AfterValidator(lambda d: d if d.tzinfo else d.replace(tzinfo=timezone.utc))]


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    name: str
    color: str


class LoginIn(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=200)


class LoginOut(BaseModel):
    token: str
    user: UserOut


def _clean_title(value: str | None) -> str | None:
    if value is None:
        return None
    value = " ".join(value.split())  # collapse whitespace/newlines
    if not value:
        raise ValueError("Title cannot be empty")
    if len(value) > config.MAX_TITLE_CHARS:
        raise ValueError(f"Title must be at most {config.MAX_TITLE_CHARS} characters")
    return value


class DocumentCreate(BaseModel):
    title: str | None = None
    content: str | None = Field(default=None, max_length=config.MAX_CONTENT_CHARS)

    _title = field_validator("title")(_clean_title)


class DocumentUpdate(BaseModel):
    """Partial update. `base_version` is the version the client last saw."""

    title: str | None = None
    content: str | None = Field(default=None, max_length=config.MAX_CONTENT_CHARS)
    base_version: int = Field(ge=1)

    _title = field_validator("title")(_clean_title)


class ShareOut(BaseModel):
    user: UserOut
    role: Literal["viewer", "editor"]
    created_at: UTCDateTime


class ShareIn(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    role: Literal["viewer", "editor"] = "editor"


class DocumentSummary(BaseModel):
    id: int
    title: str
    owner: UserOut
    access: AccessLevel
    updated_at: UTCDateTime
    updated_by: UserOut | None
    share_count: int
    excerpt: str = ""


class DocumentOut(DocumentSummary):
    content: str
    version: int
    created_at: UTCDateTime
    source_filename: str | None
    shares: list[ShareOut]


class DocumentList(BaseModel):
    owned: list[DocumentSummary]
    shared: list[DocumentSummary]
