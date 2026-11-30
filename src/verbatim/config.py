"""Settings from the environment, and the constants the NUC measurement set (README: Configuration)."""

import os
from dataclasses import dataclass
from pathlib import Path

MODEL_ID = "parakeet-tdt-0.6b-v2"
RATE = 16_000  # Parakeet's own sample rate; everything inside runs at it

MAX_FILE_BYTES = 25 * 1024 * 1024  # OpenAI's own upload limit
MAX_CLIP_SECONDS = 600
PIECE_SECONDS = 30  # a whole clip longer than this is cut at pauses into pieces no longer

HOP_SECONDS = 0.6  # re-hear the live window this often while someone talks
PREROLL_SECONDS = 0.3  # audio kept before speech starts, so its first sound is heard
PAUSE_SECONDS = 0.5  # silence this long is a pause: the item may be cut there
LONG_PAUSE_SECONDS = 1.0  # silence this long cuts the item whatever has settled
MAX_WINDOW_SECONDS = 15  # an item this long is cut mid-speech, in its quietest moment
LEFT_CONTEXT_SECONDS = 2.0  # after a cut mid-speech, the next item also hears this much before it
RIGHT_CONTEXT_SECONDS = 1.0  # and the item cut hears this much after it, for its last words
IDLE_SECONDS = 60  # a live session with no audio for this long ends
SESSION_SECONDS = 30 * 60  # and no session lasts longer


@dataclass(frozen=True)
class Config:
    api_key: str
    port: int = 8000
    workers: int = 2
    threads: int = 1
    max_live_sessions: int = 6
    max_queued_clips: int = 4
    model_dir: Path = Path("/models")
    idle_seconds: float = IDLE_SECONDS
    session_seconds: float = SESSION_SECONDS


def _int(name: str, default: int, minimum: int = 1) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    value = int(raw)
    if value < minimum:
        raise ValueError(f"{name} must be at least {minimum}, got {value}")
    return value


def from_env() -> Config:
    key = os.environ.get("VERBATIM_API_KEY", "").strip()
    if len(key) < 16:
        raise SystemExit("VERBATIM_API_KEY must be set, at least 16 characters")
    return Config(
        api_key=key,
        port=_int("VERBATIM_PORT", 8000),
        workers=_int("VERBATIM_WORKERS", 2),
        threads=_int("VERBATIM_THREADS", 1),
        max_live_sessions=_int("VERBATIM_MAX_LIVE_SESSIONS", 6),
        max_queued_clips=_int("VERBATIM_MAX_QUEUED_CLIPS", 4),
        model_dir=Path(os.environ.get("VERBATIM_MODEL_DIR", "/models")),
    )
