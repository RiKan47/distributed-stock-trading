"""Small bounded HTTP/1.x request parser for service socket handlers."""


MAX_REQUEST_LINE = 8 * 1024
MAX_HEADER_BYTES = 64 * 1024
MAX_BODY_BYTES = 1024 * 1024

_TOKEN_BYTES = frozenset(
    b"!#$%&'*+-.^_`|~"
    b"0123456789"
    b"abcdefghijklmnopqrstuvwxyz"
    b"ABCDEFGHIJKLMNOPQRSTUVWXYZ"
)


class HTTPError(Exception):
    """An invalid or unsupported request with an HTTP response status."""

    def __init__(self, status, message):
        self.status = status
        self.message = message
        super().__init__(message)


def _read_crlf_line(reader, limit, status, description):
    line = reader.readline(limit + 1)
    if len(line) > limit:
        raise HTTPError(status, f"{description} is too large")
    if line and not line.endswith(b"\r\n"):
        raise HTTPError(400, f"truncated or malformed {description}")
    return line


def _is_token(value):
    return bool(value) and all(byte in _TOKEN_BYTES for byte in value)


def _read_exactly(reader, length):
    chunks = []
    remaining = length
    while remaining:
        chunk = reader.read(remaining)
        if not chunk:
            raise HTTPError(400, "truncated request body")
        chunks.append(chunk)
        remaining -= len(chunk)
    return b"".join(chunks)


def read_request(reader):
    """Read one request from a buffered binary reader, preserving pipelined bytes.

    Return ``(method, path, headers, body)``. Header names are lowercase and
    repeated non-length fields are joined with ``, ``. Return ``None`` only on
    clean EOF before any bytes of the next request.
    """
    request_line = _read_crlf_line(reader, MAX_REQUEST_LINE, 414, "request line")
    if not request_line:
        return None

    fields = request_line[:-2].split(b" ")
    if len(fields) != 3 or not _is_token(fields[0]) or not fields[1]:
        raise HTTPError(400, "malformed request line")
    if fields[2] not in (b"HTTP/1.0", b"HTTP/1.1"):
        raise HTTPError(400, "unsupported HTTP version")
    if any(byte < 0x21 or byte == 0x7f for byte in fields[1]):
        raise HTTPError(400, "invalid request target")

    method = fields[0].decode("ascii")
    path = fields[1].decode("latin-1")
    headers = {}
    content_length_values = []
    header_bytes = 0

    while True:
        remaining = MAX_HEADER_BYTES - header_bytes
        if remaining <= 0:
            raise HTTPError(431, "request headers are too large")
        line = _read_crlf_line(reader, remaining, 431, "request headers")
        if not line:
            raise HTTPError(400, "truncated request headers")
        header_bytes += len(line)
        if line == b"\r\n":
            break

        raw_name, separator, raw_value = line[:-2].partition(b":")
        if not separator or not _is_token(raw_name):
            raise HTTPError(400, "malformed request header")
        if raw_value[:1] in (b" ", b"\t"):
            raw_value = raw_value.lstrip(b" \t")
        raw_value = raw_value.rstrip(b" \t")
        if any((byte < 0x20 and byte != 0x09) or byte == 0x7f for byte in raw_value):
            raise HTTPError(400, "invalid request header value")

        name = raw_name.decode("ascii").lower()
        value = raw_value.decode("latin-1")
        if name == "transfer-encoding":
            raise HTTPError(501, "Transfer-Encoding is not supported")
        if name == "content-length":
            content_length_values.append(value)
        if name in headers:
            headers[name] = f"{headers[name]}, {value}"
        else:
            headers[name] = value

    if len(content_length_values) > 1:
        raise HTTPError(400, "duplicate Content-Length")

    body_length = 0
    if content_length_values:
        raw_length = content_length_values[0]
        if not raw_length or any(char < "0" or char > "9" for char in raw_length):
            raise HTTPError(400, "invalid Content-Length")
        normalized_length = raw_length.lstrip("0") or "0"
        maximum_length = str(MAX_BODY_BYTES)
        if len(normalized_length) > len(maximum_length) or (
            len(normalized_length) == len(maximum_length)
            and normalized_length > maximum_length
        ):
            raise HTTPError(413, "request body is too large")
        body_length = int(normalized_length)

    body = _read_exactly(reader, body_length) if body_length else b""
    return method, path, headers, body
