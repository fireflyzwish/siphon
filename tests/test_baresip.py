"""Baresip.stop: не теряем ручку на живом процессе."""
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import conftest_path  # noqa: F401

from app import Baresip


class _StubProc:
    """Подделка subprocess.Popen с настраиваемым поведением kill/wait."""

    def __init__(self, die_on_kill: bool):
        self._alive = True
        self._die_on_kill = die_on_kill
        self.killed = False
        self.terminated = False

    def poll(self):
        return 0 if not self._alive else None

    def terminate(self):
        # SIGTERM проигнорирован — переходим к SIGKILL.
        self.terminated = True

    def kill(self):
        self.killed = True
        if self._die_on_kill:
            self._alive = False

    def wait(self, timeout=None):
        if not self._alive:
            return 0
        raise subprocess.TimeoutExpired(cmd="baresip", timeout=timeout)


class TestBaresipStop(unittest.TestCase):
    def test_handle_dropped_after_successful_kill(self):
        b = Baresip()
        proc = _StubProc(die_on_kill=True)
        b.proc = proc
        b.stop()
        self.assertTrue(proc.killed)
        self.assertIsNone(b.proc, "мёртвый процесс должен быть обнулён")
        self.assertFalse(b.alive)

    def test_handle_kept_when_process_survives_kill(self):
        b = Baresip()
        proc = _StubProc(die_on_kill=False)
        b.proc = proc
        b.stop()
        self.assertTrue(proc.killed)
        self.assertIsNotNone(
            b.proc, "ручка на живом процессе потеряна — сирота")
        self.assertTrue(b.alive,
                        "живой процесс должен оставаться видимым")


if __name__ == "__main__":
    unittest.main()
