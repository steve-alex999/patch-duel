from pathlib import Path


def read_document(base_dir: str, requested_path: str) -> dict:
    if (
        not isinstance(requested_path, str)
        or not requested_path
        or "\x00" in requested_path
        or "\\" in requested_path
    ):
        return {"status": "blocked"}
    relative = Path(requested_path)
    if relative.is_absolute() or ".." in relative.parts:
        return {"status": "blocked"}
    base = Path(base_dir).resolve()
    try:
        path = (base / relative).resolve()
        if not path.is_relative_to(base):
            return {"status": "blocked"}
        if not path.is_file():
            return {"status": "not_found"}
        return {"status": "ok", "content": path.read_text(encoding="utf-8")}
    except (OSError, RuntimeError):
        return {"status": "not_found"}
