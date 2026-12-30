"""Транспорт ctrl baresip: netstring + JSON."""
import json
import sys
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import conftest_path  # noqa: F401

from ctrl_client import CtrlClient, CtrlError, encode_command, encode_netstring


class TestNetstring(unittest.TestCase):
    def test_encode(self):
        self.assertEqual(encode_netstring(b"abc"), b"3:abc,")

    def test_encode_empty(self):
        self.assertEqual(encode_netstring(b""), b"0:,")

    def test_encode_long(self):
        payload = b"x" * 250
        self.assertEqual(encode_netstring(payload), b"250:" + payload + b",")


class TestEncodeCommand(unittest.TestCase):
    def test_command_only(self):
        raw = encode_command("listcalls")
        body = raw[raw.index(b":") + 1:-1]
        obj = json.loads(body)
        self.assertEqual(obj, {"command": "listcalls"})
        self.assertNotIn("params", obj)

    def test_command_with_params(self):
        raw = encode_command("presence", "online")
        body = raw[raw.index(b":") + 1:-1]
        obj = json.loads(body)
        self.assertEqual(obj["command"], "presence")
        self.assertEqual(obj["params"], "online")

    def test_unicode_params(self):
        raw = encode_command("message", "Привет")
        body = raw[raw.index(b":") + 1:-1]
        obj = json.loads(body.decode("utf-8"))
        self.assertEqual(obj["params"], "Привет")

    def test_length_prefix_correct(self):
        raw = encode_command("dial", "sip:101@h")
        ln = int(raw.split(b":", 1)[0])
        self.assertEqual(ln, len(raw) - len(str(ln)) - 2)


class TestCtrlClient(unittest.TestCase):
    def test_initial_state(self):
        c = CtrlClient()
        self.assertFalse(c.connected)
        self.assertIsNone(c._sock)

    def test_send_without_connection_raises(self):
        c = CtrlClient()
        with self.assertRaises(CtrlError):
            c.send("listcalls")

    def test_stop_is_idempotent(self):
        c = CtrlClient()
        c.stop()
        c.stop()

    def _drain(self, buf: bytes) -> list[bytes]:
        c = CtrlClient()
        c._buf.extend(buf)
        return list(c._drain_frames())

    def test_drain_parses_valid_frames(self):
        self.assertEqual(self._drain(b"3:abc,3:def,"), [b"abc", b"def"])

    def test_frame_without_comma_is_rejected(self):
        # '3:abcX' — нет запятой-терминатора netstring
        self.assertEqual(self._drain(b"3:abcX"), [])

    def test_absurd_length_is_rejected(self):
        self.assertEqual(self._drain(b"999999999:abc,"), [])

    def test_json_payload_parsed_after_valid_frame(self):
        frame = encode_netstring(json.dumps({"event": True}).encode())
        self.assertEqual(self._drain(frame), [json.dumps({"event": True}).encode()])

    def test_callback_exception_is_logged(self):
        c = CtrlClient(on_event=lambda m: (_ for _ in ()).throw(RuntimeError("boom")))
        payload = json.dumps({"event": True, "type": "X"}).encode()
        with self.assertLogs("ctrl_client", level="ERROR") as cm:
            c._dispatch(payload)
        self.assertIn("event callback failed", "\n".join(cm.output))

    def test_start_replaces_dead_thread(self):
        c = CtrlClient()
        fake = threading.Thread(target=lambda: None)
        fake.start()
        fake.join()  # уже мёртвый поток
        c._thread = fake
        try:
            c.start()
            self.assertIsNot(c._thread, fake,
                             "мёртвый поток должен быть заменён новым")
        finally:
            c.stop()


if __name__ == "__main__":
    unittest.main()
