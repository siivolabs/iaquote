import importlib.util

import pytest


pytestmark = pytest.mark.skipif(importlib.util.find_spec("flask") is None, reason="Flask absent de l'environnement local minimal")


def test_health(app):
    response=app.test_client().get('/api/health')
    assert response.status_code==200
    assert response.get_json()=={"database":"ok","status":"ok","version":"0.4.2"}


def test_pages_render(app):
    client=app.test_client()
    for path in ['/', '/devis/nouveau', '/catalogue', '/enrichissement', '/historique']:
        response=client.get(path)
        assert response.status_code==200
        assert b'IAQuote' in response.data
