import os
import uuid

from django.core.exceptions import ValidationError

MAX_BYTES = 20 * 1024 * 1024
ALLOWED_EXT = {"pdf", "docx", "xlsx", "pptx", "hwp", "hwpx", "png", "jpg", "txt"}


def clean_name(name: str) -> str:
    """경로 구분자(/ 와 \\)를 모두 제거한 파일명만 돌려준다."""
    return os.path.basename((name or "").replace("\\", "/"))


def get_ext(name: str) -> str:
    return os.path.splitext(clean_name(name))[1].lstrip(".").lower()


def validate_upload(f) -> None:
    ext = get_ext(f.name)
    if ext not in ALLOWED_EXT:
        raise ValidationError("허용되지 않는 파일 형식입니다. (허용: %s)" % ", ".join(sorted(ALLOWED_EXT)))
    if f.size > MAX_BYTES:
        raise ValidationError("파일 크기는 20MB 이하여야 합니다.")


def safe_stored_name(name: str) -> str:
    return f"{uuid.uuid4().hex}.{get_ext(name)}"
