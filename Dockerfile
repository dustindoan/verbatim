# verbatim: built on the box from this repo at a pinned tag (README: How to run).

# Both models and the voices, from pinned revisions, sha256 checked. Nothing is fetched at run time.
FROM python:3.12-slim AS weights
RUN pip install --no-cache-dir huggingface_hub==2.5.0
COPY fetch_weights.py /fetch_weights.py
RUN python /fetch_weights.py /models

# The service, from the lock file.
FROM python:3.12-slim AS build
COPY --from=ghcr.io/astral-sh/uv:0.7.21 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project
COPY src ./src
RUN uv sync --frozen --no-dev

FROM python:3.12-slim
RUN useradd --system --uid 10001 --no-create-home verbatim
COPY --from=weights /models /models
COPY --from=build /app /app
ENV PATH=/app/.venv/bin:$PATH PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 VERBATIM_MODEL_DIR=/models
USER verbatim
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
  CMD ["python", "-c", "import sys, urllib.request; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=4).status == 200 else 1)"]
CMD ["python", "-m", "verbatim"]
