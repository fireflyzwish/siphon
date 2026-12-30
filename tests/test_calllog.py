"""Журнал звонков: направление и статус не должны путаться."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import conftest_path  # noqa: F401

from calllog import CallLog, format_peer


class TestFormatPeer(unittest.TestCase):
    def test_sip_uri(self):
        self.assertEqual(format_peer("sip:101@127.0.0.1"), "101")

    def test_plain_number(self):
        self.assertEqual(format_peer("101"), "101")

    def test_uri_params_stripped(self):
        self.assertEqual(format_peer("sip:101@host;transport=udp"), "101")


class TestCallLogDirections(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()) / "calllog.csv"
        self.log = CallLog(path=self.tmp)

    def _ev(self, etype, cid, **kw):
        d = {"type": etype, "id": cid, "class": "call",
             "peeruri": "sip:101@x"}
        d.update(kw)
        return d

    def _run(self, events, recording=None):
        for e in events:
            self.log.on_event(e, recording)
        rows = self.log.load()
        return rows[-1] if rows else None

    def test_outgoing_answered_stays_outgoing(self):
        """Исходящий, который сняли, НЕ становится 'входящим отвеченным'."""
        row = self._run([
            self._ev("CALL_OUTGOING", "a1"),
            self._ev("CALL_RINGING", "a1"),
            self._ev("CALL_ESTABLISHED", "a1"),
            self._ev("CALL_CLOSED", "a1"),
        ])
        self.assertEqual(row["direction"], "outgoing")
        self.assertEqual(row["status"], "outgoing")

    def test_incoming_answered(self):
        row = self._run([
            self._ev("CALL_INCOMING", "b1"),
            self._ev("CALL_ESTABLISHED", "b1"),
            self._ev("CALL_CLOSED", "b1"),
        ])
        self.assertEqual(row["direction"], "incoming")
        self.assertEqual(row["status"], "answered")

    def test_incoming_missed(self):
        row = self._run([
            self._ev("CALL_INCOMING", "c1"),
            self._ev("CALL_CLOSED", "c1", param="Connection reset by user"),
        ])
        self.assertEqual(row["direction"], "incoming")
        self.assertEqual(row["status"], "missed")

    def test_established_without_prior_event(self):
        """Если CALL_RINGING не пришёл, направление всё равно outgoing."""
        row = self._run([
            self._ev("CALL_ESTABLISHED", "d1"),
            self._ev("CALL_CLOSED", "d1"),
        ])
        self.assertEqual(row["direction"], "outgoing")

    def test_untracked_closed_honours_explicit_direction(self):
        """CALL_CLOSED без истории, но с direction=incoming → missed."""
        row = self._run([
            self._ev("CALL_CLOSED", "f1", direction="incoming"),
        ])
        self.assertEqual(row["direction"], "incoming")
        self.assertEqual(row["status"], "missed")

    def test_untracked_closed_without_direction_is_outgoing(self):
        """Без direction единственное разумное умолчание — outgoing/failed."""
        row = self._run([
            self._ev("CALL_CLOSED", "f2"),
        ])
        self.assertEqual(row["direction"], "outgoing")
        self.assertEqual(row["status"], "failed")

    def test_untracked_established_with_incoming_direction(self):
        row = self._run([
            self._ev("CALL_ESTABLISHED", "f3", direction="incoming"),
            self._ev("CALL_CLOSED", "f3"),
        ])
        self.assertEqual(row["direction"], "incoming")
        self.assertEqual(row["status"], "answered")

    def test_reset_active_clears_incomplete_calls(self):
        self.log.on_event(self._ev("CALL_INCOMING", "z1"))
        self.assertIn("z1", self.log._active)
        self.log.reset_active()
        self.assertEqual(self.log._active, {})

    def test_recording_recorded(self):
        row = self._run([
            self._ev("CALL_INCOMING", "e1"),
            self._ev("CALL_ESTABLISHED", "e1"),
            self._ev("CALL_CLOSED", "e1"),
        ], recording="/tmp/x.wav")
        self.assertEqual(row["recording"], "/tmp/x.wav")


class TestCorrupt(unittest.TestCase):
    def test_invalid_utf8_does_not_crash(self):
        path = Path(tempfile.mkdtemp()) / "calllog.csv"
        path.write_bytes(b"\xff\xfe\x00\x00broken")
        self.assertEqual(CallLog(path=path).load(), [])


class TestDuration(unittest.TestCase):
    def test_zero_is_empty(self):
        self.assertEqual(CallLog.format_duration(0), "")

    def test_minutes(self):
        self.assertEqual(CallLog.format_duration(65), "1:05")

    def test_hours(self):
        self.assertEqual(CallLog.format_duration(3661), "1:01:01")

    def test_garbage(self):
        self.assertEqual(CallLog.format_duration("abc"), "")


class TestCloseActive(unittest.TestCase):
    """close_active дописывает открытые звонки, не теряя запись и длительность."""

    def setUp(self):
        self.path = Path(tempfile.mkdtemp()) / "calllog.csv"
        self.log = CallLog(path=self.path)

    def _ev(self, etype, cid):
        return {"type": etype, "id": cid, "class": "call",
                "peeruri": "sip:101@x"}

    def test_close_active_writes_row_with_recording(self):
        self.log.on_event(self._ev("CALL_OUTGOING", "x"))
        self.log.on_event(self._ev("CALL_ESTABLISHED", "x"))
        self.log.close_active(recording="/tmp/rec.wav")
        rows = self.log.load()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[-1]["direction"], "outgoing")
        self.assertEqual(rows[-1]["status"], "outgoing")
        self.assertEqual(rows[-1]["recording"], "/tmp/rec.wav")
        self.assertGreaterEqual(int(rows[-1]["duration"]), 0)
        self.assertEqual(self.log._active, {})

    def test_close_active_incoming_answered(self):
        self.log.on_event(self._ev("CALL_INCOMING", "y"))
        self.log.on_event(self._ev("CALL_ESTABLISHED", "y"))
        self.log.close_active()
        rows = self.log.load()
        self.assertEqual(rows[-1]["direction"], "incoming")
        self.assertEqual(rows[-1]["status"], "answered")
        self.assertEqual(rows[-1]["recording"], "")

    def test_close_active_without_history_is_noop(self):
        self.log.close_active(recording="/tmp/rec.wav")
        self.assertEqual(self.log.load(), [])
        self.assertEqual(self.log._active, {})

    def test_duration_uses_monotonic_clock(self):
        """Длительность считается по монотонным часам, не по wall-clock."""
        with mock.patch("calllog.time.monotonic", side_effect=[100.0, 105.0]):
            self.log.on_event({"type": "CALL_OUTGOING", "id": "m",
                               "class": "call", "peeruri": "sip:101@x"})
            self.log.on_event({"type": "CALL_ESTABLISHED", "id": "m",
                               "class": "call", "peeruri": "sip:101@x"})
            self.log.on_event({"type": "CALL_CLOSED", "id": "m",
                               "class": "call", "peeruri": "sip:101@x"})
        rows = self.log.load()
        self.assertEqual(int(rows[-1]["duration"]), 5)


if __name__ == "__main__":
    unittest.main()
