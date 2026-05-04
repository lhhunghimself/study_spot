"""
tests/test_integration.py

OWNED BY: Coordinator (Maya)
PURPOSE: End-to-end tests that exercise the full register → login → search
         → rate → edit → delete flow. These pass only when ALL THREE other
         roles' work is done. They are the Saturday-demo gate.

These tests use mocked Nominatim responses so they're deterministic in CI.
The real integration on Saturday is run live against the actual Nominatim
API; these tests are the dry-run that proves the contract assembly works.

Committed by Maya at start of Week 6. All tests fail initially. Maya updates
the responses-mock fixtures if the contract changes; tests do not change
otherwise.
"""

import os

os.environ["DATABASE_URL"] = "sqlite:///:memory:"
os.environ["SECRET_KEY"] = "test-secret"

import pytest
import responses
from sqlmodel import SQLModel, Session, select
from app import app, engine, User, Cafe, Rating


@pytest.fixture
def client():
    app.config["TESTING"] = True
    SQLModel.metadata.drop_all(engine)
    SQLModel.metadata.create_all(engine)
    with app.test_client() as c:
        yield c


def _mock_nominatim_one_result(name="Test Cafe", osm_id="42"):
    responses.add(
        responses.GET,
        "https://nominatim.openstreetmap.org/search",
        json=[{
            "osm_id": osm_id,
            "display_name": name,
            "lat": "49.28", "lon": "-123.12",
            "type": "cafe",
        }],
        status=200,
    )


# -----------------------------------------------------------------------
# Full happy path
# -----------------------------------------------------------------------

@responses.activate
def test_full_happy_path_register_search_rate(client):
    """Register → search → rate flow completes end to end."""
    _mock_nominatim_one_result("Blue Mountain", "42")

    # Register (auto-logs-in per skeleton behavior)
    r = client.post("/register", data={"username": "alice", "password": "password123"})
    assert r.status_code == 302

    # Search via the cafes page (which calls /api/cafes/search internally)
    r = client.get("/cafes?q=Vancouver")
    assert r.status_code == 200
    assert b"Blue Mountain" in r.data

    # Get the cafe_id from the database (just-inserted)
    with Session(engine) as db:
        cafe = db.exec(select(Cafe).where(Cafe.osm_id == "42")).first()
        assert cafe is not None
        cafe_id = cafe.id

    # Submit a rating
    r = client.post(
        f"/cafes/{cafe_id}/rate",
        data={"stars": "5", "review": "Great wifi", "tags": "wifi,outlets"},
    )
    assert r.status_code == 302

    # Verify the rating exists
    with Session(engine) as db:
        ratings = db.exec(select(Rating).where(Rating.cafe_id == cafe_id)).all()
        assert len(ratings) == 1
        assert ratings[0].stars == 5
        assert "wifi" in ratings[0].tags


@responses.activate
def test_edit_then_delete_own_rating(client):
    """User can edit then delete their own rating."""
    _mock_nominatim_one_result("Test Cafe", "99")

    client.post("/register", data={"username": "bob", "password": "password123"})
    client.get("/cafes?q=Anywhere")

    with Session(engine) as db:
        cafe_id = db.exec(select(Cafe).where(Cafe.osm_id == "99")).first().id

    # Rate
    client.post(f"/cafes/{cafe_id}/rate", data={"stars": "3", "tags": "wifi"})

    # Edit
    r = client.post(
        f"/cafes/{cafe_id}/edit-rating",
        data={"stars": "5", "tags": "wifi,outlets"},
    )
    assert r.status_code == 302

    with Session(engine) as db:
        rating = db.exec(select(Rating).where(Rating.cafe_id == cafe_id)).first()
        assert rating.stars == 5
        assert "outlets" in rating.tags

    # Delete
    r = client.post(f"/cafes/{cafe_id}/delete-rating")
    assert r.status_code == 302

    with Session(engine) as db:
        rating = db.exec(select(Rating).where(Rating.cafe_id == cafe_id)).first()
        assert rating is None


# -----------------------------------------------------------------------
# Authorization: cannot edit/delete another user's rating
# -----------------------------------------------------------------------

@responses.activate
def test_anonymous_cannot_rate(client):
    """An unauthenticated POST to /rate is gated."""
    _mock_nominatim_one_result()
    client.get("/cafes?q=Vancouver")

    with Session(engine) as db:
        cafe_id = db.exec(select(Cafe)).first().id

    r = client.post(f"/cafes/{cafe_id}/rate", data={"stars": "5"})
    assert r.status_code in (302, 401)


@responses.activate
def test_user_cannot_see_anothers_rating_via_edit_url(client):
    """Bob trying to edit alice's rating gets 404 (per CONTRACTS.md ownership rule)."""
    _mock_nominatim_one_result()

    # Alice rates
    client.post("/register", data={"username": "alice", "password": "password123"})
    client.get("/cafes?q=Vancouver")
    with Session(engine) as db:
        cafe_id = db.exec(select(Cafe)).first().id
    client.post(f"/cafes/{cafe_id}/rate", data={"stars": "5", "tags": "wifi"})
    client.post("/logout")

    # Bob registers and tries to access the edit form for cafe_id
    # (he has no rating of his own, so the edit form shouldn't exist for him)
    client.post("/register", data={"username": "bob", "password": "password123"})

    r = client.get(f"/cafes/{cafe_id}/edit-rating")
    # 404, not 403 — bob can't tell if alice's rating exists
    assert r.status_code == 404, "Non-owner edit attempt must return 404 per CONTRACTS.md"
