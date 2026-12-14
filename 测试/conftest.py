import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "源代码"))

from confirm import ConfirmationGate  # noqa: E402
from services import StudyService  # noqa: E402
from store import StudyStore  # noqa: E402


@pytest.fixture
def store(tmp_path):
    return StudyStore(tmp_path / "test.db")


@pytest.fixture
def service(store):
    return StudyService(store)


@pytest.fixture
def gate():
    return ConfirmationGate()
