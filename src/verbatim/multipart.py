"""multipart/form-data, read as it streams in and kept in memory, with a cap. Nothing touches disk,
and an oversized upload is refused as soon as it passes the cap."""

from collections.abc import AsyncIterator
from dataclasses import dataclass

from python_multipart.multipart import MultipartParser, parse_options_header

OVERHEAD = 64 * 1024  # room for the form's other fields and boundaries


class BadForm(Exception):
    pass


class TooLarge(Exception):
    pass


@dataclass
class Form:
    fields: dict[str, str]
    files: dict[str, bytes]


async def read_form(
    content_type: str, content_length: str | None, body: AsyncIterator[bytes], max_file_bytes: int
) -> Form:
    kind, params = parse_options_header(content_type)
    boundary = params.get(b"boundary")
    if kind != b"multipart/form-data" or not boundary:
        raise BadForm("expected multipart/form-data")
    cap = max_file_bytes + OVERHEAD
    if content_length and content_length.isdigit() and int(content_length) > cap:
        raise TooLarge

    form = Form({}, {})
    part: dict = {}
    header: list[bytes] = [b"", b""]

    def on_part_begin() -> None:
        part.clear()
        part.update(headers={}, data=bytearray())

    def on_header_field(data: bytes, start: int, end: int) -> None:
        header[0] += data[start:end]

    def on_header_value(data: bytes, start: int, end: int) -> None:
        header[1] += data[start:end]

    def on_header_end() -> None:
        part["headers"][header[0].strip().lower()] = header[1].strip()
        header[0], header[1] = b"", b""

    def on_part_data(data: bytes, start: int, end: int) -> None:
        part["data"] += data[start:end]
        if len(part["data"]) > max_file_bytes:
            raise TooLarge

    def on_part_end() -> None:
        _, disposition = parse_options_header(part["headers"].get(b"content-disposition", b""))
        name = disposition.get(b"name", b"").decode("utf-8", "replace")
        if not name:
            return
        if b"filename" in disposition:
            form.files[name] = bytes(part["data"])
        elif len(part["data"]) <= 1024:
            form.fields[name] = part["data"].decode("utf-8", "replace")
        else:
            raise BadForm(f"field {name} is too long")

    parser = MultipartParser(
        boundary,
        {
            "on_part_begin": on_part_begin,
            "on_header_field": on_header_field,
            "on_header_value": on_header_value,
            "on_header_end": on_header_end,
            "on_part_data": on_part_data,
            "on_part_end": on_part_end,
        },
    )
    total = 0
    async for chunk in body:
        total += len(chunk)
        if total > cap:
            raise TooLarge
        try:
            parser.write(chunk)
        except TooLarge:
            raise
        except Exception as e:
            raise BadForm(str(e)) from e
    try:
        parser.finalize()
    except Exception as e:
        raise BadForm(str(e)) from e
    return form
