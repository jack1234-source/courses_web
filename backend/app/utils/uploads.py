import os
import uuid
from pathlib import Path
from fastapi import HTTPException, UploadFile, status

from backend.app.config import settings

UPLOAD_CATEGORIES = {
    "thumbnails": {
        "extensions": {".jpg", ".jpeg", ".png", ".webp"},
        "mime_prefixes": ("image/jpeg", "image/png", "image/webp"),
        "max_bytes": settings.MAX_THUMBNAIL_BYTES,
    },
    "videos": {
        "extensions": {".mp4", ".webm", ".mov"},
        "mime_prefixes": ("video/mp4", "video/webm", "video/quicktime"),
        "max_bytes": settings.MAX_VIDEO_BYTES,
    },
    "resources": {
        "extensions": {".pdf", ".zip", ".py", ".js", ".ts", ".sql", ".txt", ".md", ".json"},
        "mime_prefixes": (
            "application/pdf",
            "application/zip",
            "application/x-zip-compressed",
            "text/",
            "application/json",
            "application/javascript",
            "application/octet-stream",
        ),
        "max_bytes": settings.MAX_RESOURCE_BYTES,
    },
}


async def save_validated_upload(file: UploadFile, category: str) -> tuple[str, str]:
    if category not in UPLOAD_CATEGORIES:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unsupported upload category.")

    rules = UPLOAD_CATEGORIES[category]
    original_name = Path(file.filename or "upload").name
    ext = Path(original_name).suffix.lower()
    if ext not in rules["extensions"]:
        allowed = ", ".join(sorted(rules["extensions"]))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file extension '{ext}'. Allowed: {allowed}.",
        )

    content_type = (file.content_type or "").lower()
    if content_type and not any(content_type.startswith(prefix) for prefix in rules["mime_prefixes"]):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid file content type for upload.",
        )

    content = await file.read()
    if not content:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded file is empty.")
    if len(content) > rules["max_bytes"]:
        max_mb = rules["max_bytes"] // (1024 * 1024)
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds maximum size of {max_mb} MB.",
        )

    base_dir = Path(settings.UPLOAD_DIR).resolve()
    target_dir = (base_dir / category).resolve()
    if not str(target_dir).startswith(str(base_dir) + os.sep):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid upload path.")

    os.makedirs(target_dir, exist_ok=True)
    safe_filename = f"{uuid.uuid4().hex}{ext}"
    dest_path = (target_dir / safe_filename).resolve()
    if not str(dest_path).startswith(str(target_dir) + os.sep):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid upload destination.")

    with open(dest_path, "wb") as out:
        out.write(content)

    return f"/uploads/{category}/{safe_filename}", original_name
