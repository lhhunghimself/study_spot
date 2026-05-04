"""
tests/test_cafe_routes.py

OWNED BY: Server-side (Devon)
PURPOSE: Verify all cafe-related routes match CONTRACTS.md.

These tests were committed by the coordinator at the start of Week 6.
All 8 tests fail initially — they pass when Devon implements the routes.

Mocking strategy: external Nominatim calls are mocked using `responses`
library so tests are deterministic and don't require network. The Nominatim
API contract is fixed in this file — if it ever changes, update both the
mock and `CONTRACTS.md`.
"""

import json
import os

os.environ["DATABASE_URL"] = "sqlite:///:memory:"
os.environ["SECRET_KEY"] = "test-secret"

import pytest
import responses
from sqlmodel import SQLModel, Session, select
from app import app, engine, User, Cafe, Rating  # Cafe, Rating don't exist yet — Jamal adds them


@pytest.fixture
def client():
    app.config["TESTING"] = True
    SQLModel.metadata.drop_all(engine)
    SQLModel.metadata.create_all(engine)
    with app.test_client() as c:
        yield c


@pytest.fixture
def logged_in_client(client):
    client.post("/register", data={"username": "alice", "password": "password123"})
    return client


def _seed_cafe(name="Test Cafe", osm_id="12345"):
    with Session(engine) as db:
        cafe = Cafe(
            osm_id=osm_id,
            name=name,
            address="123 Test St",
            lat=49.28,
            lon=-123.12,
        )
        db.add(cafe)
        db.commit()
        db.refresh(cafe)
        return cafe.id


# -----------------------------------------------------------------------
# /cafes — list/browse
# -----------------------------------------------------------------------

def test_cafes_list_loads_anonymously(client):
    """GET /cafes is accessible without login."""
    response = client.get("/cafes")
    assert response.status_code == 200


def test_cafes_list_filter_by_tags_uses_AND_semantics(client):
    """When ?tags=wifi,outlets, only cafes that have BOTH tags appear."""
    cafe_a = _seed_cafe("Cafe A", "111")
    cafe_b = _seed_cafe("Cafe B", "222")

    with Session(engine) as db:
        user = User(username="bob", password_hash="x")
        db.add(user)
        db.commit()
        db.refresh(user)

        # Cafe A has both wifi and outlets
        db.add(Rating(user_id=user.id, cafe_id=cafe_a, stars=5, tags=["wifi", "outlets"]))
        # Cafe B has only wifi
        db.add(Rating(user_id=user.id, cafe_id=cafe_b, stars=4, tags=["wifi"]))
        db.commit()

    response = client.get("/cafes?tags=wifi,outlets")
    body = response.data.decode()
    assert "Cafe A" in body
    assert "Cafe B" not in body  # AND, not OR


# -----------------------------------------------------------------------
# /api/cafes/search — Nominatim proxy
# -----------------------------------------------------------------------

@responses.activate
def test_search_returns_results_envelope_on_success(client):
    """/api/cafes/search returns JSON envelope shape from CONTRACTS.md."""
    responses.add(
        responses.GET,
        "https://nominatim.openstreetmap.org/search",
        json=[{
            "osm_id": "999",
            "display_name": "Blue Mountain Coffee, Main St, Vancouver",
            "lat": "49.28", "lon": "-123.12",
            "type": "cafe",
        }],
        status=200,
    )

    response = client.get("/api/cafes/search?q=Vancouver")
    assert response.status_code == 200
    data = response.get_json()
    assert "results" in data
    assert "error" in data
    assert data["error"] is None
    assert len(data["results"]) == 1
    assert data["results"][0]["name"] == "Blue Mountain Coffee, Main St, Vancouver"


@responses.activate
def test_search_returns_503_envelope_on_rate_limit(client):
    """When Nominatim returns 429, server returns 503 with rate_limited error."""
    responses.add(
        responses.GET,
        "https://nominatim.openstreetmap.org/search",
        status=429,
    )

    response = client.get("/api/cafes/search?q=Vancouver")
    assert response.status_code == 503
    data = response.get_json()
    assert data["error"] == "rate_limited"
    assert data["results"] == []
    assert "message" in data


@responses.activate
def test_search_returns_503_envelope_on_timeout(client):
    """When Nominatim times out, server returns 503 with timeout error."""
    from requests.exceptions import Timeout

    responses.add(
        responses.GET,
        "https://nominatim.openstreetmap.org/search",
        body=Timeout(),
    )

    response = client.get("/api/cafes/search?q=Vancouver")
    assert response.status_code == 503
    data = response.get_json()
    assert data["error"] == "timeout"


# -----------------------------------------------------------------------
# /cafes/<id>/rate — submit a rating
# -----------------------------------------------------------------------

def test_post_rate_requires_login(client):
    """POST /cafes/<id>/rate without login is rejected."""
    cafe_id = _seed_cafe()
    response = client.post(f"/cafes/{cafe_id}/rate", data={"stars": "5"})
    # Flask-Login redirects to login page — 302 is the auth gate.
    assert response.status_code in (302, 401)


def test_post_rate_creates_rating_row(logged_in_client):
    """Submitting a valid rating writes a row and redirects."""
    cafe_id = _seed_cafe()
    response = logged_in_client.post(
        f"/cafes/{cafe_id}/rate",
        data={"stars": "5", "review": "Great spot", "tags": "wifi,quiet"},
    )
    assert response.status_code == 302  # redirect to /cafes/<id>

    with Session(engine) as db:
        ratings = db.exec(select(Rating).where(Rating.cafe_id == cafe_id)).all()
        assert len(ratings) == 1
        assert ratings[0].stars == 5
        assert "wifi" in ratings[0].tags
        assert "quiet" in ratings[0].tags


def test_post_rate_rejects_invalid_tag(logged_in_client):
    """A tag value not in the enum is rejected."""
    cafe_id = _seed_cafe()
    response = logged_in_client.post(
        f"/cafes/{cafe_id}/rate",
        data={"stars": "4", "tags": "not_a_real_tag"},
        follow_redirects=True,
    )
    # The CONTRACTS.md says HTTP 400 with flash; behavior is "redirect back with flash"
    body = response.data.decode().lower()
    assert "invalid" in body or "tag" in body
