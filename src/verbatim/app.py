"""The HTTP and WebSocket routes (README: The contract)."""

import asyncio
import hmac
import json
import logging
import time
from contextlib import asynccontextmanager
from dataclasses import dataclass

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse, PlainTextResponse, Response
from starlette.routing import Route, WebSocketRoute
from starlette.websockets import WebSocket

from verbatim import config as c
from verbatim.audio import AudioTooLong, InvalidAudio, decode
from verbatim.clips import transcribe
from verbatim.live import Session, error_event
from verbatim.multipart import BadForm, TooLarge, read_form
from verbatim.scheduler import FINAL, Scheduler

log = logging.getLogger("verbatim")


def error(status: int, code: str, message: str, kind: str = "invalid_request_error", **headers: str) -> JSONResponse:
    return JSONResponse({"error": {"message": message, "type": kind, "code": code}}, status, headers=headers or None)


@dataclass
class State:
    engine: object = None
    scheduler: Scheduler | None = None
    ready: bool = False
    live: int = 0
    clips: int = 0


def create_app(cfg: c.Config, make_engine=None) -> Starlette:
    if make_engine is None:
        from verbatim.engine import Engine

        def make_engine():
            return Engine(cfg.model_dir, cfg.threads)

    state = State()
    expected = f"Bearer {cfg.api_key}".encode()

    def authorized(headers) -> bool:
        return hmac.compare_digest(headers.get("authorization", "").encode(), expected)

    async def load() -> None:
        t = time.monotonic()
        try:
            state.engine = await asyncio.to_thread(make_engine)
            state.ready = await state.scheduler.run(FINAL, state.engine.selftest)
        except Exception:
            log.exception("loading the model failed")
            return
        log.info(
            "ready=%s load_s=%.1f workers=%d threads=%d", state.ready, time.monotonic() - t, cfg.workers, cfg.threads
        )

    @asynccontextmanager
    async def lifespan(app):
        state.scheduler = Scheduler(cfg.workers)
        state.scheduler.start()
        loading = asyncio.create_task(load())
        yield
        loading.cancel()
        await state.scheduler.stop()

    async def healthz(request: Request) -> Response:
        if state.ready:
            return JSONResponse({"status": "ok", "model": c.MODEL_ID})
        return JSONResponse({"status": "starting"}, 503)

    async def models(request: Request) -> Response:
        if not authorized(request.headers):
            return error(401, "invalid_api_key", "missing or wrong key")
        return JSONResponse({"object": "list", "data": [{"id": c.MODEL_ID, "object": "model", "owned_by": "verbatim"}]})

    async def transcriptions(request: Request) -> Response:
        if not authorized(request.headers):
            return error(401, "invalid_api_key", "missing or wrong key")
        if not state.ready:
            return error(503, "not_ready", "the model is still loading", "server_error", **{"Retry-After": "5"})
        try:
            form = await read_form(
                request.headers.get("content-type", ""),
                request.headers.get("content-length"),
                request.stream(),
                c.MAX_FILE_BYTES,
            )
        except TooLarge:
            return error(413, "file_too_large", "files are limited to 25 MB")
        except BadForm as e:
            return error(400, "invalid_request", str(e))
        if form.fields.get("model") != c.MODEL_ID:
            return error(400, "model_not_found", f"the only model is {c.MODEL_ID}")
        if form.fields.get("language", "en").lower() != "en":
            return error(400, "unsupported_language", "only en is supported")
        response_format = form.fields.get("response_format", "json")
        if response_format not in ("json", "text"):
            return error(400, "unsupported_response_format", "response_format is json or text")
        data = form.files.get("file")
        if not data:
            return error(400, "invalid_request", "a file is required")
        if state.clips >= cfg.max_queued_clips:
            return error(503, "server_busy", "too many clips waiting", "server_error", **{"Retry-After": "5"})
        state.clips += 1
        t = time.monotonic()
        try:
            audio = await asyncio.to_thread(decode, data, c.MAX_CLIP_SECONDS)
            text, pieces = await transcribe(audio, state.engine, state.scheduler)
        except AudioTooLong:
            return error(400, "audio_too_long", "clips are limited to 10 minutes")
        except InvalidAudio:
            return error(400, "invalid_audio", "the file could not be decoded as audio")
        finally:
            state.clips -= 1
        log.info("clip audio_s=%.1f pieces=%d wall_s=%.2f", len(audio) / c.RATE, pieces, time.monotonic() - t)
        if response_format == "text":
            return PlainTextResponse(text)
        return JSONResponse({"text": text})

    async def deny(ws: WebSocket, status: int, code: str, message: str) -> None:
        try:
            await ws.send_denial_response(error(status, code, message))
        except RuntimeError:  # the server can't send an HTTP response to a WebSocket handshake
            await ws.close(code=1008)

    async def realtime(ws: WebSocket) -> None:
        if not authorized(ws.headers):
            return await deny(ws, 401, "invalid_api_key", "missing or wrong key")
        if ws.query_params.get("intent", "transcription") != "transcription":
            return await deny(ws, 400, "unsupported_intent", "only intent=transcription is served")
        if ws.query_params.get("model", c.MODEL_ID) != c.MODEL_ID:
            return await deny(ws, 400, "model_not_found", f"the only model is {c.MODEL_ID}")
        if not state.ready:
            return await deny(ws, 503, "not_ready", "the model is still loading")
        await ws.accept()
        if state.live >= cfg.max_live_sessions:
            await ws.send_text(json.dumps(error_event("server_busy", "too many live sessions", "server_error")))
            await ws.close(code=1013)
            return
        state.live += 1
        try:
            await Session(ws, state.engine, state.scheduler, cfg).run()
        finally:
            state.live -= 1

    app = Starlette(
        routes=[
            Route("/healthz", healthz),
            Route("/v1/models", models),
            Route("/v1/audio/transcriptions", transcriptions, methods=["POST"]),
            WebSocketRoute("/v1/realtime", realtime),
        ],
        lifespan=lifespan,
    )
    app.state.verbatim = state
    return app
