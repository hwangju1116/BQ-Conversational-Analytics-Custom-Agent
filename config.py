import os
from pathlib import Path
from typing import Optional


def _load_dotenv(dotenv_path: Optional[Path] = None) -> None:
    if dotenv_path is None:
        dotenv_path = Path(__file__).resolve().parent / ".env"

    if dotenv_path.is_file():
        try:
            with open(dotenv_path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    key, val = line.split("=", 1)
                    key = key.strip()
                    val = val.strip().strip("'\"")
                    # Do not overwrite already existing environment variables
                    if key not in os.environ:
                        os.environ[key] = val
        except Exception:
            pass


_load_dotenv()

# ==============================================================================
# Global Configuration Variables (Read from .env or environment variables)
# ==============================================================================
GCP_PROJECT_ID: str = os.getenv("GCP_PROJECT_ID", "")
GCP_REGION: str = os.getenv("GCP_REGION", "")
GCP_LOCATION: str = os.getenv("GCP_LOCATION", "")
DATA_AGENT_ID: str = os.getenv("DATA_AGENT_ID", "")
SERVICE_NAME: str = os.getenv("SERVICE_NAME", "")
