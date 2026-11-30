"""python -m verbatim: serve on VERBATIM_PORT (README: How to run)."""

import logging

import uvicorn

from verbatim.app import create_app
from verbatim.config import from_env


def main() -> None:
    cfg = from_env()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    uvicorn.run(
        create_app(cfg),
        host="0.0.0.0",
        port=cfg.port,
        ws_max_size=1 << 20,
        proxy_headers=False,
        server_header=False,
        access_log=False,
        log_level="info",
    )


if __name__ == "__main__":
    main()
