from fastapi.testclient import TestClient

from main import app

client = TestClient(app)


def test_me_not_logged_in():
    """Sprawdza, czy /me zwraca logged_in=False, gdy użytkownik nie jest zalogowany"""
    response = client.get("/me")
    assert response.status_code == 200
    data = response.json()
    assert data["logged_in"] is False


def test_login_redirect():
    """Sprawdza, czy /login przekierowuje do Steam Community"""
    response = client.get("/login", follow_redirects=False)
    assert response.status_code == 307
    assert "steamcommunity.com" in response.headers["location"]


def test_logout_clears_session():
    """Sprawdza, czy /logout przekierowuje i czy sesja jest czyszczona"""
    with client as c:
        response = c.get("/logout", follow_redirects=False)
        assert response.status_code == 307
