"""Запись звонков: повторная запись и пустые файлы."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import conftest_path  # noqa: F401

import recorder as recmod
from recorder import Recorder


class _FakeProc:
    def __init__(self):
        self.rc = None

    def poll(self):
        return self.rc

    def terminate(self):
        self.rc = 0

    def kill(self):
        self.rc = -9

    def wait(self, timeout=None):
        if self.rc is None:
            self.rc = 0
        return 0


class TestRecorderMixLoopbacks(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.popen_calls = []

    def test_loopbacks_recreated_for_second_recording(self):
        """null-sink остаётся загруженным, но loopback'и должны оживать снова."""
        rec = Recorder(out_dir=self.tmp)
        rec._run = lambda cmd, timeout=3.0: {
            ("pactl", "list", "short", "sinks"): "62 SiphonRecSink sink\n",
            ("pactl", "get-default-sink"): "sink0\n",
            ("pactl", "get-default-source"): "src0\n",
        }.get(tuple(cmd), "")
        procs = []

        def fake_popen(cmd, *a, **k):
            self.popen_calls.append(cmd)
            p = _FakeProc()
            procs.append(p)
            return p

        with mock.patch.object(recmod.subprocess, "Popen", fake_popen), \
                mock.patch.object(recmod.time, "sleep", lambda _s: None):
            self.assertEqual(rec.ensure_mix_source(), "SiphonRecSink.monitor")
            # после первой записи loopback'и остановлены, а sink остался
            rec._stop_loopbacks()
            self.assertEqual(rec.ensure_mix_source(), "SiphonRecSink.monitor")
        loopbacks = [c for c in self.popen_calls if c[0] == "pw-loopback"]
        self.assertEqual(len(loopbacks), 4)

    def test_recording_file_created_0600(self):
        import stat
        rec = Recorder(out_dir=self.tmp)
        rec._pick_target = lambda: "target"
        rec.available = lambda: True
        with mock.patch.object(recmod.subprocess, "Popen",
                               lambda *a, **k: _FakeProc()):
            path = rec.start("private")
        self.assertIsNotNone(path)
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        rec._proc = None
        rec._path = None
        rec._loopbacks = []

    def test_audio_device_override(self):
        rec = Recorder(out_dir=self.tmp)
        rec._run = lambda cmd, timeout=3.0: "default-from-pactl\n"
        rec.set_audio_devices("pulse,my-mic", "pulse,my-sink")
        self.assertEqual(rec._input_source(), "my-mic")
        self.assertEqual(rec._default_sink(), "my-sink")
        rec.set_audio_devices("alsa,default", "alsa,default")
        self.assertEqual(rec._input_source(), "default-from-pactl")
        self.assertEqual(rec._default_sink(), "default-from-pactl")

    def test_empty_recording_removed_and_returns_none(self):
        rec = Recorder(out_dir=self.tmp)
        path = self.tmp / "empty.wav"
        path.write_bytes(b"RIFF" + b"\0" * 40)  # 44 байта — только заголовок
        rec._proc = _FakeProc()
        rec._proc.rc = None
        rec._path = path
        messages = []
        rec.on_state = lambda active, text: messages.append((active, text))
        result = rec.stop()
        self.assertIsNone(result)
        self.assertFalse(path.exists())
        self.assertTrue(any("запись пуста" in t for _, t in messages))

    def test_dead_previous_process_cleaned_on_next_start(self):
        rec = Recorder(out_dir=self.tmp)
        old = self.tmp / "old.wav"
        old.write_bytes(b"RIFF" + b"\0" * 40)
        dead = _FakeProc()
        dead.rc = -1
        rec._proc = dead
        rec._path = old
        rec._run = lambda cmd, timeout=3.0: ""
        rec.start("x")
        self.assertFalse(old.exists())

    def test_nonempty_recording_returned_and_chmod(self):
        rec = Recorder(out_dir=self.tmp)
        path = self.tmp / "ok.wav"
        path.write_bytes(b"x" * 100)
        rec._proc = _FakeProc()
        rec._proc.rc = 0
        rec._path = path
        result = rec.stop()
        self.assertEqual(result, path)
        self.assertTrue(path.exists())

    def test_run_ignores_stderr_and_nonzero_rc(self):
        def fake_run(cmd, **kw):
            return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="Failure: boom")
        with mock.patch.object(recmod.subprocess, "run", fake_run):
            self.assertEqual(Recorder._run(["pactl", "x"]), "")

    def test_run_returns_stdout_only_on_success(self):
        def fake_run(cmd, **kw):
            return subprocess.CompletedProcess(cmd, 0, stdout="ok\n", stderr="warn\n")
        with mock.patch.object(recmod.subprocess, "run", fake_run):
            self.assertEqual(Recorder._run(["pactl", "x"]), "ok\n")

    def test_short_name_matches_exactly(self):
        self.assertEqual(Recorder._short_name("62\tSiphonRecSink\tsink"),
                         "SiphonRecSink")
        self.assertEqual(Recorder._short_name("62 SiphonRecSink sink"),
                         "SiphonRecSink")
        self.assertNotEqual(Recorder._short_name("62\tSiphonRecSink2\tsink"),
                            "SiphonRecSink")


if __name__ == "__main__":
    unittest.main()
