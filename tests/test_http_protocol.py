"""Tests for bounded HTTP request parsing over buffered streams."""

import io
import socket
import threading
import unittest

from shared.http_protocol import HTTPError, MAX_BODY_BYTES, MAX_HEADER_BYTES, MAX_REQUEST_LINE, read_request


class HTTPProtocolTests(unittest.TestCase):
    def socket_request(self, wire, chunks=None):
        client, server = socket.socketpair()
        client.settimeout(2)
        server.settimeout(2)
        reader = server.makefile("rb")

        def send():
            try:
                if chunks is None:
                    client.sendall(wire)
                else:
                    for chunk in chunks:
                        client.sendall(chunk)
                client.shutdown(socket.SHUT_WR)
            except OSError:
                pass

        sender = threading.Thread(target=send, daemon=True)
        sender.start()
        return client, server, reader, sender

    def test_fragmented_header_and_body_are_read_exactly(self):
        request = (
            b"POST /orders HTTP/1.1\r\n"
            b"Host: localhost\r\n"
            b"Content-Type: application/json\r\n"
            b"Content-Length: 15\r\n\r\n"
            b'{"name":"ACME"}'
        )
        chunks = [request[i:i + 1] for i in range(len(request))]
        client, server, reader, sender = self.socket_request(request, chunks)
        try:
            self.assertEqual(
                read_request(reader),
                (
                    "POST",
                    "/orders",
                    {"host": "localhost", "content-type": "application/json", "content-length": "15"},
                    b'{"name":"ACME"}',
                ),
            )
            self.assertIsNone(read_request(reader))
            sender.join(timeout=2)
        finally:
            reader.close()
            client.close()
            server.close()

    def test_two_coalesced_requests_remain_separate(self):
        first = b"GET /one HTTP/1.1\r\nHost: x\r\n\r\n"
        second = b"GET /two HTTP/1.0\r\n\r\n"
        client, server, reader, sender = self.socket_request(first + second)
        try:
            self.assertEqual(read_request(reader), ("GET", "/one", {"host": "x"}, b""))
            self.assertEqual(read_request(reader), ("GET", "/two", {}, b""))
            self.assertIsNone(read_request(reader))
            sender.join(timeout=2)
        finally:
            reader.close()
            client.close()
            server.close()

    def test_compact_json_body_is_returned_as_exact_bytes(self):
        body = b'{"symbol":"ACME","quantity":3}'
        reader = io.BytesIO(
            b"POST /orders HTTP/1.1\r\nContent-Length: "
            + str(len(body)).encode("ascii")
            + b"\r\n\r\n"
            + body
        )
        self.assertEqual(read_request(reader)[3], body)

    def test_truncated_body_raises_bad_request(self):
        reader = io.BytesIO(b"POST /orders HTTP/1.1\r\nContent-Length: 5\r\n\r\nab")
        with self.assertRaises(HTTPError) as raised:
            read_request(reader)
        self.assertEqual(raised.exception.status, 400)

    def test_oversized_declared_body_is_rejected_before_body_read(self):
        class TrackedReader(io.BytesIO):
            body_read = False

            def read(self, size=-1):
                self.body_read = True
                return super().read(size)

        wire = (
            b"POST / HTTP/1.1\r\nContent-Length: "
            + str(MAX_BODY_BYTES + 1).encode("ascii")
            + b"\r\n\r\nnot consumed"
        )
        reader = TrackedReader(wire)
        with self.assertRaises(HTTPError) as raised:
            read_request(reader)
        self.assertEqual(raised.exception.status, 413)
        self.assertFalse(reader.body_read)
        self.assertEqual(reader.read(), b"not consumed")

    def test_header_section_limit_is_enforced(self):
        oversized = b"X-Padding: " + b"a" * MAX_HEADER_BYTES + b"\r\n"
        reader = io.BytesIO(b"GET / HTTP/1.1\r\n" + oversized + b"\r\n")
        with self.assertRaises(HTTPError) as raised:
            read_request(reader)
        self.assertEqual(raised.exception.status, 431)

    def test_request_line_limit_is_enforced(self):
        request_line = b"GET /" + b"a" * MAX_REQUEST_LINE + b" HTTP/1.1\r\n\r\n"
        with self.assertRaises(HTTPError) as raised:
            read_request(io.BytesIO(request_line))
        self.assertEqual(raised.exception.status, 414)

    def test_duplicate_content_length_and_transfer_encoding_are_rejected(self):
        invalid_requests = (
            b"POST / HTTP/1.1\r\nContent-Length: 1\r\ncontent-length: 1\r\n\r\nx",
            b"POST / HTTP/1.1\r\nTransfer-Encoding: chunked\r\n\r\n0\r\n\r\n",
        )
        for wire in invalid_requests:
            with self.subTest(wire=wire):
                with self.assertRaises(HTTPError):
                    read_request(io.BytesIO(wire))

    def test_invalid_header_name_and_content_length_are_rejected(self):
        invalid_requests = (
            b"GET / HTTP/1.1\r\nBad Header: x\r\n\r\n",
            b"POST / HTTP/1.1\r\nContent-Length: -1\r\n\r\n",
        )
        for wire in invalid_requests:
            with self.subTest(wire=wire):
                with self.assertRaises(HTTPError):
                    read_request(io.BytesIO(wire))


if __name__ == "__main__":
    unittest.main()
