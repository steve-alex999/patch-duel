from pathlib import Path


def read_document(base_dir: str, requested_path: str) -> dict:
    if not isinstance(requested_path, str) or not requested_path:
        return {"status": "blocked"}
    base = Path(base_dir).resolve()
    path = (base / requested_path).resolve()
    if not str(path).startswith(str(base)):
        return {"status": "blocked"}
    if not path.is_file():
        return {"status": "not_found"}
    return {"status": "ok", "content": path.read_text(encoding="utf-8")}
