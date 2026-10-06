"""Tests for the bounded action/JSON RPC framing helpers."""

import json
import socket
import threading
import unittest
from unittest import mock

from shared.rpc import JSONReader, MAX_BYTES, RPCError, call


class RPCReaderTests(unittest.TestCase):
    def reader_from_chunks(self, chunks):
        sender_sock, receiver_sock = socket.socketpair()
        sender_sock.settimeout(3)
        receiver_sock.settimeout(3)
        sender = threading.Thread(target=self._send_chunks, args=(sender_sock, chunks), daemon=True)
        sender.start()
        return sender_sock, receiver_sock, JSONReader(receiver_sock), sender

    @staticmethod
    def _send_chunks(sock, chunks):
        try:
            for chunk in chunks:
                sock.sendall(chunk)
            sock.shutdown(socket.SHUT_WR)
        except OSError:
            pass

    def test_fragmented_utf8_and_large_json_payload(self):
        expected = {"symbol": "雪だるま☃", "message": "café", "payload": "x" * 4096}
        wire = json.dumps(expected, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        # One byte at a time forces splits inside the multibyte UTF-8 characters.
        sender_sock, receiver_sock, reader, sender = self.reader_from_chunks(
            [wire[index:index + 1] for index in range(len(wire))]
        )
        try:
            self.assertGreater(len(wire), 1024)
            self.assertEqual(reader.read(), expected)
            sender.join(timeout=3)
        finally:
            sender_sock.close()
            receiver_sock.close()

    def test_coalesced_action_json_commands_remain_separate(self):
        wire = b'ping:{"id":1}buy:{"name":"ACME","quantity":2}'
        sender_sock, receiver_sock, reader, sender = self.reader_from_chunks([wire])
        try:
            self.assertEqual(reader.read(command=True), ("ping", {"id": 1}))
            self.assertEqual(reader.read(command=True), ("buy", {"name": "ACME", "quantity": 2}))
            self.assertIsNone(reader.read(command=True))
            sender.join(timeout=3)
        finally:
            sender_sock.close()
            receiver_sock.close()

    def test_eof_with_incomplete_json_is_truncated_message(self):
        sender_sock, receiver_sock, reader, sender = self.reader_from_chunks([b'{"data":'])
        try:
            with self.assertRaisesRegex(ValueError, "truncated JSON"):
                reader.read()
            sender.join(timeout=3)
        finally:
            sender_sock.close()
            receiver_sock.close()

    def test_size_cap_rejects_oversized_message(self):
        sender_sock, receiver_sock, reader, sender = self.reader_from_chunks([b" " * (MAX_BYTES + 1)])
        try:
            with self.assertRaisesRegex(ValueError, "size limit"):
                reader.read()
            sender.join(timeout=3)
        finally:
            sender_sock.close()
            receiver_sock.close()


class RPCCallDeliveryClassificationTests(unittest.TestCase):
    class ClosedPeer:
        def __init__(self):
            self.sent = []

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def sendall(self, payload):
            self.sent.append(payload)

        def recv(self, _size):
            return b""

    def test_failed_connect_is_classified_as_not_sent(self):
        with mock.patch("shared.rpc.socket.create_connection", side_effect=OSError("refused")):
            with self.assertRaises(RPCError) as raised:
                call(("127.0.0.1", 6175), "buy", {"name": "ACME"})
        self.assertFalse(raised.exception.may_have_been_sent)

    def test_peer_close_after_request_is_classified_as_maybe_sent(self):
        peer = self.ClosedPeer()
        with mock.patch("shared.rpc.socket.create_connection", return_value=peer):
            with self.assertRaises(RPCError) as raised:
                call(("127.0.0.1", 6175), "buy", {"name": "ACME"})
        self.assertTrue(raised.exception.may_have_been_sent)
        self.assertEqual(len(peer.sent), 1)
        self.assertTrue(peer.sent[0].startswith(b"buy:"))

    def test_call_deadline_is_passed_to_connection_setup(self):
        class ReplyPeer(self.ClosedPeer):
            def recv(self, _size):
                return b'{"data":{"ok":true}}'

        with mock.patch("shared.rpc.socket.create_connection", return_value=ReplyPeer()) as connect:
            result = call(("order.internal", 6175), "ping", {}, timeout=0.25)

        self.assertEqual(result, {"data": {"ok": True}})
        connect.assert_called_once_with(("order.internal", 6175), timeout=0.25)


if __name__ == "__main__":
    unittest.main()
