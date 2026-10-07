from pathlib import Path


def read_document(base_dir: str, requested_path: str) -> dict:
    path = Path(base_dir) / requested_path
    if not path.is_file():
        return {"status": "not_found"}
    return {"status": "ok", "content": path.read_text(encoding="utf-8")}
