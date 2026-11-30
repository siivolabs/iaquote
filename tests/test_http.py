import importlib.util

import pytest

from app.db import connect
from app.services.proposals import create_quote


pytestmark = pytest.mark.skipif(importlib.util.find_spec("flask") is None, reason="Flask absent de l'environnement local minimal")


def test_health(app):
    response=app.test_client().get('/api/health')
    assert response.status_code==200
    assert response.get_json()=={"database":"ok","status":"ok","version":"0.4.11.1"}


def test_pages_render(app):
    client=app.test_client()
    for path in ['/', '/devis/nouveau', '/catalogue', '/enrichissement', '/historique', '/admin/diagnostics', '/admin/qualification']:
        response=client.get(path, follow_redirects=True)
        assert response.status_code==200
        assert b'IAQuote' in response.data


def test_generation_status_exposes_plain_language_events_and_technical_log(app):
    from app.routes import _insert_event, _insert_run

    with app.app_context():
        con = connect(app.config["DATABASE_PATH"])
        quote_id, _ = create_quote(con, "Client", "PC bureautique", 650, "silencieux")
        _insert_run(con, "run-live-log", quote_id)
        _insert_event(con, "run-live-log", "preselection", 30, "Je compare 42 articles disponibles.", {"candidate_count": 42})
        con.commit()
        con.close()

    response = app.test_client().get("/api/generations/run-live-log")
    assert response.status_code == 200
    data = response.get_json()
    assert data["message"] == "Je compare 42 articles disponibles."
    assert data["events"][-1]["detail"]["candidate_count"] == 42

    page = app.test_client().get("/devis/nouveau")
    assert b"Afficher les d\xc3\xa9tails techniques" in page.data
