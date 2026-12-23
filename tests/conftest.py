"""Общая настройка тестов: offscreen Qt и изолированный домашний каталог."""
import os
import shutil
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
# Тесты проверяют русские строки по умолчанию — фиксируем локаль.
os.environ["LANG"] = "ru_RU.UTF-8"
os.environ.pop("LC_ALL", None)
os.environ.pop("LC_MESSAGES", None)

_TEST_HOME = tempfile.mkdtemp(prefix="siphon-test-home-")
os.environ["SIPHON_HOME"] = _TEST_HOME

from PyQt6.QtWidgets import QApplication  # noqa: E402

_app = QApplication.instance() or QApplication(["siphon-tests"])


def pytest_sessionfinish(session, exitstatus):  # noqa: ARG001
    shutil.rmtree(_TEST_HOME, ignore_errors=True)
