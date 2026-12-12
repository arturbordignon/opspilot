import pytest

from opspilot.core.config import get_settings
from opspilot.core.tools import ToolContext
from opspilot.demo.templates import create_workspace


@pytest.fixture(autouse=True)
def fresh_workspace(tmp_path, monkeypatch):
    """Every test gets its own data folder holding a freshly seeded Brightline client."""
    monkeypatch.setenv("OPSPILOT_DATA", str(tmp_path))
    monkeypatch.setenv("OPSPILOT_AUTOPILOT", "0")
    monkeypatch.delenv("OPSPILOT_WORKSPACE", raising=False)
    create_workspace("brightline", "brightline")
    yield


@pytest.fixture
def ctx():
    return ToolContext(run_id=None, agent="test", settings=get_settings())


def submit_outcome(**fields):
    """A scripted turn that ends a run."""
    return {"tools": [("submit_outcome", fields)]}


SUPPORT_OUTCOME = dict(ticket_id=1, category="other", priority="low", resolution="resolved",
                       kb_articles=[], actions=[], summary="done")
