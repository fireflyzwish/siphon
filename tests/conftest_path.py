"""Делает каталог проекта импортируемым из тестов и изолирует окружение.

Работает и при запуске через pytest (tests/conftest.py), и через
`unittest discover`: тесты не должны трогать настоящие настройки
и не должны открывать окна на реальном дисплее.
"""
import atexit
import os
import shutil
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
# Тесты проверяют русские строки по умолчанию — фиксируем локаль.
os.environ["LANG"] = "ru_RU.UTF-8"
os.environ.pop("LC_ALL", None)
os.environ.pop("LC_MESSAGES", None)
if "SIPHON_HOME" not in os.environ:
    _tmp_home = tempfile.mkdtemp(prefix="siphon-test-home-")
    os.environ["SIPHON_HOME"] = _tmp_home
    atexit.register(shutil.rmtree, _tmp_home, ignore_errors=True)

# QApplication нужен до создания любых QWidget (MainWindow в тестах).
from PyQt6.QtWidgets import QApplication  # noqa: E402

_app = QApplication.instance() or QApplication(["siphon-tests"])
