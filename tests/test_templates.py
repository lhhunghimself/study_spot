"""
tests/test_templates.py

OWNED BY: Client-side (Priya)
PURPOSE: Verify the templates render the right elements and forms,
         per CONTRACTS.md section 3 endpoint shapes.

These tests assert on STRUCTURAL ELEMENTS (form actions, input names,
selectors) NOT TEXT CONTENT. Priya can change copy, headings, layout
freely without breaking tests. Tests break only if the form structure
or required inputs change.

These tests were committed by the coordinator at the start of Week 6.
All tests fail initially — they pass when Priya creates the templates
AND Devon's routes return them.
"""

import os

os.environ["DATABASE_URL"] = "sqlite:///:memory:"
os.environ["SECRET_KEY"] = "test-secret"

import pytest
from bs4 import BeautifulSoup
from sqlmodel import SQLModel, Session
from app import app, engine, User, Cafe, Rating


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


def _seed_cafe():
    with Session(engine) as db:
        cafe = Cafe(osm_id="123", name="Test", address="X", lat=0, lon=0)
        db.add(cafe)
        db.commit()
        db.refresh(cafe)
        return cafe.id


# -----------------------------------------------------------------------
# /cafes — list page structure
# -----------------------------------------------------------------------

def test_cafes_list_page_has_search_form(client):
    """The cafe list has a search form pointing at GET /cafes with a `q` input."""
    response = client.get("/cafes")
    soup = BeautifulSoup(response.data, "html.parser")
    form = soup.find("form", attrs={"action": "/cafes", "method": ["get", "GET"]})
    assert form is not None, "Search form missing"
    assert form.find("input", attrs={"name": "q"}) is not None, "Missing q input"


def test_cafes_list_page_has_tag_filter_controls(client):
    """The cafe list page has tag filter controls (checkboxes or links) for the six tags."""
    response = client.get("/cafes")
    soup = BeautifulSoup(response.data, "html.parser")
    # Look for the tag value as an attribute (input value=, link href=, etc.)
    # rather than displayed text — display formatting (e.g. underscore→space) shouldn't break this.
    html = str(soup)
    for tag in ["wifi", "outlets", "quiet", "late_hours", "seating", "outdoor"]:
        # The tag value should appear in some input's value attribute or anchor href
        assert (
            f'value="{tag}"' in html
            or f'value=\'{tag}\'' in html
            or f"tags={tag}" in html  # link-style filter
        ), f"Tag {tag!r} not present as a filter control on cafes list page"


# -----------------------------------------------------------------------
# /cafes/<id> — detail page structure
# -----------------------------------------------------------------------

def test_cafe_detail_has_rate_form_when_logged_in(logged_in_client):
    """The detail page shows a rating form for logged-in users with no existing rating."""
    cafe_id = _seed_cafe()
    response = logged_in_client.get(f"/cafes/{cafe_id}")
    soup = BeautifulSoup(response.data, "html.parser")
    form = soup.find("form", attrs={"action": f"/cafes/{cafe_id}/rate"})
    assert form is not None, f"Rating form missing on /cafes/{cafe_id}"
    assert form.find("input", attrs={"name": "stars"}) is not None
    # tags input could be checkbox group or single field — check for at least one
    tag_inputs = form.find_all(attrs={"name": "tags"}) + form.find_all(attrs={"name": "tags[]"})
    assert len(tag_inputs) > 0, "No tags input found in rate form"


def test_cafe_detail_no_rate_form_when_anonymous(client):
    """Anonymous users see the page but no rating form."""
    cafe_id = _seed_cafe()
    response = client.get(f"/cafes/{cafe_id}")
    soup = BeautifulSoup(response.data, "html.parser")
    form = soup.find("form", attrs={"action": f"/cafes/{cafe_id}/rate"})
    assert form is None, "Rating form should not appear for anonymous users"


# -----------------------------------------------------------------------
# Edit rating form
# -----------------------------------------------------------------------

def test_edit_rating_form_action_points_at_correct_route(logged_in_client):
    """The edit form posts to /cafes/<id>/edit-rating per the contract."""
    cafe_id = _seed_cafe()
    # First create a rating so the edit page is reachable
    logged_in_client.post(
        f"/cafes/{cafe_id}/rate",
        data={"stars": "4", "tags": "wifi"},
    )

    response = logged_in_client.get(f"/cafes/{cafe_id}/edit-rating")
    assert response.status_code == 200
    soup = BeautifulSoup(response.data, "html.parser")
    form = soup.find("form", attrs={"action": f"/cafes/{cafe_id}/edit-rating", "method": ["post", "POST"]})
    assert form is not None, "Edit form missing or has wrong action/method"
    assert form.find("input", attrs={"name": "stars"}) is not None
