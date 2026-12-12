import pytest
from fastapi.testclient import TestClient

from opspilot.api.app import app
from opspilot.core import db, workspace
from opspilot.demo.templates import create_workspace


def test_each_client_has_its_own_database():
    create_workspace("lumen", "lumen")
    with workspace.use("brightline"):
        brightline = {r["name"] for r in db.query("SELECT name FROM vendors")}
    with workspace.use("lumen"):
        lumen = {r["name"] for r in db.query("SELECT name FROM vendors")}
    assert "Oakridge Woodworks" in brightline and "Oakridge Woodworks" not in lumen
    assert "Altura Green Imports" in lumen
    assert workspace.db_path("lumen") != workspace.db_path("brightline")


def test_blank_template_starts_empty_with_editable_help_articles():
    profile = create_workspace("acme", "blank", name="Acme Plumbing", industry="Plumbing")
    assert profile.name == "Acme Plumbing" and workspace.list_slugs() == ["acme", "brightline"]
    with workspace.use("acme"):
        assert db.query_one("SELECT COUNT(*) AS n FROM customers")["n"] == 0
        assert db.query_one("SELECT COUNT(*) AS n FROM kb_articles")["n"] == 2


@pytest.mark.parametrize("slug", ["A", "x", "has space", "-lead"])
def test_slugs_are_validated(slug):
    with pytest.raises(ValueError):
        create_workspace(slug, "blank", name="X")


def test_duplicate_workspace_is_refused():
    with pytest.raises(ValueError, match="already exists"):
        create_workspace("brightline", "brightline")


def test_requests_are_scoped_by_header():
    create_workspace("lumen", "lumen")
    with TestClient(app) as c:
        lumen = c.get("/api/records/vendors", headers={"X-Workspace": "lumen"})
        assert lumen.status_code == 404  # vendors is not an exposed table
        orders = c.get("/api/records/orders", headers={"X-Workspace": "lumen"}).json()
        assert {o["id"] for o in orders} == {"O-2001", "O-2002", "O-2003", "O-2004"}
        assert c.get("/api/records/orders").json()[0]["id"].startswith("O-10")
        assert c.get("/api/metrics", headers={"X-Workspace": "ghost"}).status_code == 404


def test_each_client_is_its_own_a2a_agent():
    create_workspace("lumen", "lumen")
    with TestClient(app) as c:
        card = c.get("/w/lumen/.well-known/agent-card.json").json()
        assert card["name"] == "Lumen Coffee Roasters back office"
        assert card["supportedInterfaces"][0]["url"] == "http://testserver/w/lumen/a2a"
        assert c.get("/w/ghost/.well-known/agent-card.json").status_code == 404


def test_agency_can_onboard_a_client_over_the_api():
    with TestClient(app) as c:
        r = c.post("/api/workspaces", json={"slug": "harbor", "name": "Harbor Dental", "template": "blank"})
        assert r.status_code == 201
        assert {w["slug"] for w in c.get("/api/workspaces").json()} == {"brightline", "harbor"}
        assert c.post("/api/workspaces", json={"slug": "harbor", "name": "Again"}).status_code == 422
