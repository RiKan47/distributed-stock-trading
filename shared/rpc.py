"""Bounded readers for the original action:JSON protocol and JSON replies."""
import json
import socket

MAX_BYTES = 1 << 20


class RPCError(Exception):
    def __init__(self, message, may_have_been_sent):
        super().__init__(message)
        self.may_have_been_sent = may_have_been_sent


class JSONReader:
    def __init__(self, sock):
        self.sock = sock
        self.buffer = b""

    def read(self, command=False):
        while True:
            try:
                raw = self.buffer.decode("utf-8")
                text = raw
                action = None
                if command:
                    action, text = text.split(":", 1)
                    if not action or len(action) > 64 or not action.replace("_", "").isalnum():
                        raise ValueError("invalid action")
                text = text.lstrip()
                prefix = len(raw) - len(text)
                value, end = json.JSONDecoder().raw_decode(text)
                if not isinstance(value, dict):
                    raise ValueError("RPC payload must be an object")
                consumed = len(raw[:prefix+end].encode("utf-8"))
                self.buffer = self.buffer[consumed:]
                return (action, value) if command else value
            except (UnicodeDecodeError, json.JSONDecodeError):
                pass
            except ValueError as error:
                # Missing separator is an incomplete command; other validation
                # errors are definitive and must not trigger unbounded reads.
                if not command or b":" in self.buffer:
                    raise error
            chunk = self.sock.recv(min(4096, MAX_BYTES + 1 - len(self.buffer)))
            if not chunk:
                if not self.buffer:
                    return None
                raise ValueError("truncated JSON message")
            self.buffer += chunk
            if len(self.buffer) > MAX_BYTES:
                raise ValueError("RPC message exceeds size limit")


def call(address, action, data, timeout=5):
    sent = False
    try:
        with socket.create_connection(address, timeout=timeout) as sock:
            payload = f"{action}:{json.dumps(data)}".encode()
            if len(payload) > MAX_BYTES:
                raise ValueError("RPC message exceeds size limit")
            sent = True  # Even a partial write can have reached the peer.
            sock.sendall(payload)
            response = JSONReader(sock).read()
            if response is None:
                raise ValueError("peer closed without a reply")
            return response
    except (OSError, ValueError) as error:
        raise RPCError(str(error), sent) from error
