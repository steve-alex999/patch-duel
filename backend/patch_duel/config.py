import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")


@dataclass(frozen=True)
class Settings:
    data_dir: Path = Path(os.environ.get("PATCH_DUEL_DATA_DIR", str(ROOT / ".data"))).resolve()
    api_port: int = int(os.environ.get("PATCH_DUEL_API_PORT", "8000"))
    ui_port: int = int(os.environ.get("PATCH_DUEL_UI_PORT", "5173"))
    ollama_url: str = os.environ.get("PATCH_DUEL_OLLAMA_URL", "http://127.0.0.1:11434")
    model: str = os.environ.get("PATCH_DUEL_MODEL", "")
    default_mode: str = os.environ.get("PATCH_DUEL_MODE", "practice")

    @property
    def database(self):
        return self.data_dir / "patch-duel.sqlite3"

    @property
    def origins(self):
        return {
            f"http://{host}:{port}"
            for host in ("localhost", "127.0.0.1")
            for port in (self.api_port, self.ui_port)
        }

    def validate_model_url(self):
        parsed = urlsplit(self.ollama_url)
        if (
            parsed.scheme != "http"
            or parsed.hostname not in ("127.0.0.1", "localhost", "::1")
            or parsed.username
            or parsed.password
            or parsed.path not in ("", "/")
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError("Ollama must be a backend-configured loopback HTTP service")
