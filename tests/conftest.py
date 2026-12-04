import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from jobfinder import db



@pytest.fixture
def board_json():
    return json.loads((Path(__file__).parent / "fixtures" / "ashby_board.json").read_text())


@pytest.fixture
def conn(tmp_path):
    c = db.connect(tmp_path / "jf.db")
    yield c
    c.close()


@pytest.fixture
def now():
    return datetime(2026, 12, 4, 12, 0, tzinfo=UTC)
