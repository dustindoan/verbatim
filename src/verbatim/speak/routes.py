"""POST /v1/audio/speech and GET /v1/audio/voices (README: Speech)."""

import json
from collections.abc import AsyncIterator, Callable

from starlette.requests import Request
from starlette.responses import JSONResponse, Response, StreamingResponse
from starlette.routing import Route

from verbatim import config as c
from verbatim.errors import error
from verbatim.speak.formats import TYPES, encoded
from verbatim.speak.voice import Voice, VoiceFailed


class BadRequest(Exception):
    def __init__(self, code: str, message: str, status: int = 400):
        self.response = error(status, code, message)


class Speech(StreamingResponse):
    """Whatever ends the response, a caller hanging up above all, ends the speaking too."""

    def __init__(self, first: bytes, pcm: AsyncIterator[bytes], audio: AsyncIterator[bytes], media_type: str):
        async def body() -> AsyncIterator[bytes]:
            yield first
            async for data in audio:
                yield data

        super().__init__(body(), media_type=media_type)
        self._pcm, self._audio = pcm, audio

    async def __call__(self, scope, receive, send) -> None:
        try:
            await super().__call__(scope, receive, send)
        finally:
            await close(self._audio, self._pcm)


async def close(*iterators) -> None:
    for it in iterators:
        await it.aclose()


async def read(request: Request, voices: list[str]) -> tuple[str, str, str]:
    """The text, the voice and the format asked for."""
    raw = b""
    async for chunk in request.stream():
        raw += chunk
        if len(raw) > c.MAX_SPEECH_BODY_BYTES:
            raise BadRequest("text_too_long", "the request is too large", 413)
    try:
        body = json.loads(raw)
    except ValueError:
        body = None
    if not isinstance(body, dict):
        raise BadRequest("invalid_request", "the body must be a JSON object")
    if body.get("model") != c.SPEECH_MODEL_ID:
        raise BadRequest("model_not_found", f"the only model that speaks is {c.SPEECH_MODEL_ID}")
    text = body.get("input")
    if not isinstance(text, str) or not any(ch.isalnum() for ch in text):
        raise BadRequest("invalid_request", "input must be text with something in it to say")
    if len(text) > c.MAX_SPEECH_CHARS:
        raise BadRequest("text_too_long", f"input is limited to {c.MAX_SPEECH_CHARS} characters")
    voice = body.get("voice", c.SPEECH_VOICE)
    if voice not in voices:
        raise BadRequest("voice_not_found", "no such voice; GET /v1/audio/voices lists them")
    to = body.get("response_format", "mp3")
    if to not in list(TYPES):  # a list, so that what can't be hashed is refused too
        raise BadRequest("unsupported_response_format", f"response_format is one of {', '.join(TYPES)}")
    if body.get("speed", 1) != 1:
        raise BadRequest("unsupported_speed", "only speed 1 is supported")
    if body.get("stream_format", "audio") != "audio":
        raise BadRequest("unsupported_stream_format", "only stream_format audio is supported")
    return text, voice, to


def routes(voice: Voice, cfg: c.Config, authorized: Callable) -> list[Route]:
    async def speech(request: Request) -> Response:
        if not authorized(request.headers):
            return error(401, "invalid_api_key", "missing or wrong key")
        try:
            text, name, to = await read(request, voice.names)
        except BadRequest as e:
            return e.response
        if not voice.ready:
            return error(503, "not_ready", "the voice is not ready", "server_error", **{"Retry-After": "5"})
        if voice.queued >= cfg.max_queued_speech:
            return error(503, "server_busy", "too much waiting to be spoken", "server_error", **{"Retry-After": "5"})
        pcm = voice.speak(text, name)
        audio = encoded(to, pcm)
        try:
            first = await anext(audio)  # so a voice that fails before a sound is an error, not a cut-off clip
        except VoiceFailed:
            await close(audio, pcm)
            return error(500, "speech_failed", "the voice failed; try again", "server_error")
        return Speech(first, pcm, audio, TYPES[to])

    async def voices(request: Request) -> Response:
        if not authorized(request.headers):
            return error(401, "invalid_api_key", "missing or wrong key")
        return JSONResponse({"voices": [{"id": v, "name": v.replace("-", " ").title()} for v in voice.names]})

    return [
        Route("/v1/audio/speech", speech, methods=["POST"]),
        Route("/v1/audio/voices", voices),
    ]
