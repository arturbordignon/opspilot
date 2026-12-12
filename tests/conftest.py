import pytest

from opspilot.core import db
from opspilot.core.config import get_settings
from opspilot.core.tools import ToolContext


@pytest.fixture(autouse=True)
def fresh_db(tmp_path, monkeypatch):
    """Every test gets its own freshly seeded database and mailbox, and no background worker."""
    monkeypatch.setenv("OPSPILOT_DB", str(tmp_path / "test.db"))
    monkeypatch.setenv("OPSPILOT_MAILBOX", str(tmp_path / "mailbox"))
    monkeypatch.setenv("OPSPILOT_AUTOPILOT", "0")
    db.init_db(reset=True)
    yield


@pytest.fixture
def ctx():
    return ToolContext(run_id=None, agent="test", settings=get_settings())


def submit_outcome(**fields):
    """A scripted turn that ends a run."""
    return {"tools": [("submit_outcome", fields)]}


SUPPORT_OUTCOME = dict(ticket_id=1, category="other", priority="low", resolution="resolved",
                       kb_articles=[], actions=[], summary="done")
