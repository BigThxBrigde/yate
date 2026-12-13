"""JSON-RPC 2.0 message framing for LSP over stdio.

Every message is a JSON object wrapped in an HTTP-like header::

    Content-Length: 75\\r\\n
    Content-Type: application/vscode-jsonrpc; charset=utf-8\\r\\n
    \\r\\n
    {"jsonrpc":"2.0", ...}

Only ``Content-Length`` is required; extra header lines (servers may emit
``Content-Type``) are tolerated.  The framing functions are pure where
possible so they can be unit tested without a subprocess.
"""

from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
from typing import cast
from urllib.parse import unquote, urlparse

#: Protocol version advertised to the server.
JSONRPC: str = "2.0"

#: Maximum body size accepted for one message (32 MiB).  Guards against a
#: corrupt length prefix making the reader allocate forever.
MAX_MESSAGE_BYTES: int = 32 * 1024 * 1024

#: Maximum header block size (64 KiB).  A server that never sends the blank
#: CRLF terminator must not grow the header buffer without bound.
MAX_HEADER_BYTES: int = 64 * 1024

#: Recursive JSON value (PEP 695 ``type`` statement, lazily evaluated, so the
#: self-reference is legal on 3.12): the shape every wire payload obeys.
#: Unlike ``Any`` it statically rejects non-JSON values, so a payload builder
#: or consumer that puts a buffer or widget into the wire format turns red.
type JsonValue = None | bool | int | float | str | list[JsonValue] | dict[str, JsonValue]

#: A JSON object: the mapping shape of every JSON-RPC request, response and
#: params payload.  This is the alias owner module (the wire concept lives
#: here); disk-borne JSON consumers import it along the legal downward edge.
type JsonObject = dict[str, JsonValue]


class LspProtocolError(RuntimeError):
    """Raised when a peer violates the LSP framing protocol."""


def encode_message(payload: dict[str, object]) -> bytes:
    """Serialize *payload* with the standard LSP header."""
    body = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return b"Content-Length: " + str(len(body)).encode("ascii") + b"\r\n\r\n" + body


def build_request(
    request_id: int, method: str, params: dict[str, object] | None = None
) -> dict[str, object]:
    """Build a JSON-RPC request message with an id and optional params."""
    msg: dict[str, object] = {"jsonrpc": JSONRPC, "id": request_id, "method": method}
    if params is not None:
        msg["params"] = params
    return msg


def build_notification(
    method: str, params: dict[str, object] | None = None
) -> dict[str, object]:
    """Build a JSON-RPC notification (no id, no response expected)."""
    msg: dict[str, object] = {"jsonrpc": JSONRPC, "method": method}
    if params is not None:
        msg["params"] = params
    return msg


def build_response(request_id: int, result: object) -> dict[str, object]:
    """Build a success response echoing *request_id* with a raw result."""
    return {"jsonrpc": JSONRPC, "id": request_id, "result": result}


def build_error(request_id: int, code: int, message: str) -> dict[str, object]:
    """Build a JSON-RPC error response for *request_id*."""
    return {
        "jsonrpc": JSONRPC,
        "id": request_id,
        "error": {"code": code, "message": message},
    }


def parse_headers(header_block: bytes) -> int:
    """Extract the body length from a CRLF terminated header block."""
    length: int | None = None
    for raw_line in header_block.split(b"\r\n"):
        if not raw_line:
            continue
        name, sep, value = raw_line.partition(b":")
        if not sep:
            raise LspProtocolError(f"malformed header line: {raw_line!r}")
        if name.strip().lower() == b"content-length":
            try:
                length = int(value.strip())
            except ValueError as exc:
                raise LspProtocolError("invalid Content-Length") from exc
    if length is None:
        raise LspProtocolError("missing Content-Length header")
    if length < 0 or length > MAX_MESSAGE_BYTES:
        raise LspProtocolError(f"Content-Length out of range: {length}")
    return length


def decode_body(body: bytes) -> dict[str, object]:
    """Decode a JSON message body; LSP always uses UTF-8."""
    try:
        data: object = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise LspProtocolError(f"invalid JSON body: {exc}") from exc
    if not isinstance(data, dict):
        raise LspProtocolError("message body is not a JSON object")
    return cast(dict[str, object], data)


async def read_message(reader: object) -> dict[str, object] | None:
    """Read one framed message from an asyncio-style stream reader.

    Returns ``None`` on clean EOF before the next header starts.  Accepts
    anything implementing ``readline()`` and ``readexactly(n)`` (the test
    suite uses an in-memory implementation as well as real pipe streams):
    the object boundary keeps that duck-typed injection seam open, and the
    cast only restates the two-method contract read_message relies on.
    """
    stream = cast(asyncio.StreamReader, reader)
    header_lines = b""
    while True:
        line = await stream.readline()
        if line == b"":
            if header_lines:
                raise LspProtocolError("EOF in the middle of message headers")
            return None
        header_lines += line
        if len(header_lines) > MAX_HEADER_BYTES:
            # A server that never sends the blank CRLF line terminator must
            # not grow our buffer without bound.
            raise LspProtocolError("oversized headers")
        if line in (b"\r\n", b"\n"):
            break
    length = parse_headers(header_lines)
    body = await stream.readexactly(length)
    return decode_body(body)


# --------------------------------------------------------------------- URIs

def _url_path_to_pathname(url_path: str) -> str:
    """Percent-decode an URL path component and map a Windows drive prefix.

    Replaces ``urllib.request.url2pathname`` (deprecated in 3.14): turns
    ``/D:/foo`` into ``D:/foo`` on Windows and leaves POSIX paths alone.
    """
    decoded = unquote(url_path)
    if (
        os.name == "nt"
        and len(decoded) >= 3
        and decoded[0] == "/"
        and decoded[1].isascii()
        and decoded[1].isalpha()
        and decoded[2] == ":"
    ):
        decoded = decoded[1:]
    return decoded


def path_to_uri(path: Path | str) -> str:
    """Convert a filesystem path to an LSP ``file://`` URI."""
    return Path(path).resolve().as_uri()


def uri_to_path(uri: str) -> Path:
    """Convert a ``file://`` URI back to a filesystem path.

    Also tolerates servers that misuse the uri fields with a bare OS path.
    """
    # A bare Windows drive path ("C:\\foo\\bar") is not a URI: urlparse
    # would read the drive letter as a one-character scheme, so hand it
    # straight to Path before any parsing.  Real file:// URIs have a
    # longer scheme and are unaffected.
    if len(uri) >= 2 and uri[0].isascii() and uri[0].isalpha() and uri[1] == ":":
        return Path(uri)
    parsed = urlparse(uri)
    if parsed.scheme == "file":
        # Decode percent escapes and turn /D:/foo into a Windows drive path.
        return Path(_url_path_to_pathname(parsed.path))
    if parsed.scheme == "":
        return Path(unquote(uri))
    # Unknown scheme (untitled:, ...): use the path portion when present.
    return Path(_url_path_to_pathname(parsed.path)) if parsed.path else Path(uri)


def canonical_uri(uri: str) -> str:
    """Normalize any URI spelling to the canonical ``file://`` form.

    Converts via :func:`uri_to_path` then :func:`path_to_uri`, so a
    drive-escaped echo from a server (``file:///d%3A/x.py``) and the
    locally built URI (``file:///D:/x.py``) compare equal: the drive
    letter is uppercased on every platform (on Windows ``resolve()``
    would do it anyway, on POSIX nothing else normalizes it).  URIs
    with a non-``file`` scheme (``untitled:``, unknown schemes) are
    returned unchanged.
    """
    parsed = urlparse(uri)
    if parsed.scheme != "file":
        return uri
    path = uri_to_path(uri)
    # Normalize the drive-letter segment case ("/d:/x.py" -> "/D:/x.py"):
    # servers echo the drive percent-escaped and sometimes lowercased,
    # while the locally built form always carries the uppercase drive.
    # Known tradeoff: on POSIX a literal "/d:/" directory indistinguishable
    # from a drive echo gets uppercased too -- the two spellings decode to
    # the same string, so choosing Windows semantics here is unavoidable.
    s = str(path)
    if s[:1].isascii() and s[:1].isalpha() and s[1:2] == ":":
        s = s[0].upper() + s[1:]
    elif (
        s[:1] == "/" and s[1:2].isascii() and s[1:2].isalpha() and s[2:3] == ":"
    ):
        s = "/" + s[1].upper() + s[2:]
    return path_to_uri(Path(s))


def uri_file_name(uri: str) -> str:
    """File name portion of a URI (for logs/messages)."""
    tail = uri.rstrip("/").rsplit("/", 1)[-1]
    return unquote(tail.split("?", 1)[0])
