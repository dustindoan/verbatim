import os
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import httpx
import pytest
import uvicorn
from fakes import FakeVoice

from verbatim.app import create_app
from verbatim.config import Config

KEY = "test-key-0123456789abcdef"
FIXTURES = Path(__file__).parent / "fixtures"


@contextmanager
def running(make_engine, wait_ready: bool = True, make_voice=FakeVoice, **settings) -> Iterator[str]:
    """A real uvicorn server on a free port, in a thread. Yields host:port, once /healthz says ready
    unless `wait_ready` is false. `make_voice=None` runs the real voice."""
    cfg = Config(api_key=KEY, **settings)
    server = uvicorn.Server(
        uvicorn.Config(
            create_app(cfg, make_engine, make_voice), host="127.0.0.1", port=0, log_level="warning", ws_max_size=1 << 20
        )
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 120  # two real models on a busy machine take a while
    try:
        while not server.started:
            assert time.monotonic() < deadline, "server did not start"
            time.sleep(0.01)
        host = f"127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}"
        while wait_ready and httpx.get(f"http://{host}/healthz").status_code != 200:
            assert time.monotonic() < deadline, "server did not become ready"
            time.sleep(0.05)
        yield host
    finally:
        server.should_exit = True
        thread.join(10)


@pytest.fixture(scope="module")
def fake_server() -> Iterator[str]:
    from fakes import FakeEngine

    with running(FakeEngine) as host:
        yield host


@pytest.fixture
def auth() -> dict:
    return {"Authorization": f"Bearer {KEY}"}


def model_dir() -> Path | None:
    d = os.environ.get("VERBATIM_MODEL_DIR")
    return Path(d) if d and (Path(d) / "parakeet").exists() else None
