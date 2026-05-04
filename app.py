"""
Course 506 Week 5 Skeleton — Flask + Postgres + SQLModel + Bootstrap

Single-file Flask app demonstrating the architecture of a web application:
- Server (Flask) handles HTTP requests
- Database (Postgres via SQLModel) stores user state across requests
- Sessions (Flask sessions) keep users logged in across requests
- Templates render HTML to send back to the browser

The home page serves the static site you sync from your S3 bucket into
S3_content/. Login, register, logout, and about are Flask-rendered routes.

This file is meant to be readable top-to-bottom. No Blueprints, no app factory,
no advanced Flask patterns. Just enough to teach the architecture.
"""

import json
import os
from datetime import datetime, timezone
from pathlib import Path

import requests
from flask import (
    Flask, render_template, request, redirect, url_for, session, flash, g, jsonify,
    send_from_directory, abort,
)
from flask_login import (
    LoginManager, UserMixin, login_user, logout_user, current_user, login_required,
)
from sqlmodel import SQLModel, Field, Session, create_engine, select
from sqlalchemy import Column, JSON, UniqueConstraint
from werkzeug.security import generate_password_hash, check_password_hash

# ---------------------------------------------------------------------------
# Application setup
# ---------------------------------------------------------------------------

app = Flask(__name__)

# Secret key signs the session cookie so users can't tamper with it.
# In production this comes from an environment variable and is a long random string.
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-secret-not-for-production")

# Database URL. Postgres runs in a separate container; the URL points there.
# For local testing without Docker, override with sqlite:
#   DATABASE_URL=sqlite:///dev.db python app.py
DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql://app:app@db:5432/app")

# SQLModel uses SQLAlchemy underneath. The engine is the connection pool.
engine = create_engine(DATABASE_URL, echo=False)

# Path to the synced S3 content. Students populate this with `aws s3 sync`.
S3_CONTENT_DIR = Path(__file__).parent / "S3_content"


# ---------------------------------------------------------------------------
# Database model
# ---------------------------------------------------------------------------

class User(SQLModel, UserMixin, table=True):
    """User account. UserMixin gives Flask-Login what it needs:
    is_authenticated, is_active, is_anonymous, get_id().
    """
    __tablename__ = "users"

    id: int | None = Field(default=None, primary_key=True)
    username: str = Field(unique=True, index=True, max_length=80)
    password_hash: str = Field(max_length=255)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


# ---------------------------------------------------------------------------
# Tag enum (CONTRACTS.md section 2)
# ---------------------------------------------------------------------------

VALID_TAGS = {"wifi", "outlets", "quiet", "late_hours", "seating", "outdoor"}


def parse_and_validate_tags(raw):
    """Parse tag input from a form. Returns validated list, or raises ValueError.

    Accepts either:
      - A list of strings (from `request.form.getlist("tags")` — multiple
        checkboxes with name="tags")
      - A comma-separated string (from a single text input or test fixtures)
      - Empty / None — returns empty list
    """
    if not raw:
        return []
    if isinstance(raw, list):
        tags = [t.strip() for t in raw if t and t.strip()]
    else:
        tags = [t.strip() for t in raw.split(",") if t.strip()]
    invalid = [t for t in tags if t not in VALID_TAGS]
    if invalid:
        raise ValueError(f"Invalid tag(s): {', '.join(invalid)}")
    return tags


# ---------------------------------------------------------------------------
# New models — Cafe (cached from Nominatim) and Rating
# ---------------------------------------------------------------------------

class Cafe(SQLModel, table=True):
    """Cached entry from Nominatim. Never refreshed in Week 6 (known limitation)."""
    __tablename__ = "cafes"

    id: int | None = Field(default=None, primary_key=True)
    osm_id: str = Field(unique=True, index=True, max_length=50)
    name: str = Field(max_length=200)
    address: str | None = Field(default=None, max_length=500)
    lat: float
    lon: float
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class Rating(SQLModel, table=True):
    """A user's rating of a cafe. UNIQUE(user_id, cafe_id) — one per pair."""
    __tablename__ = "ratings"
    __table_args__ = (
        UniqueConstraint("user_id", "cafe_id", name="uq_ratings_user_cafe"),
    )

    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id", index=True)
    cafe_id: int = Field(foreign_key="cafes.id", index=True)
    stars: int = Field(ge=1, le=5)
    review: str | None = Field(default=None, max_length=1000)
    # tags is a JSON array of strings. The JSON column type comes from
    # SQLAlchemy directly — SQLModel doesn't ship a built-in JSON Field shortcut.
    tags: list[str] = Field(default_factory=list, sa_column=Column(JSON, nullable=False, default=list))
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


# ---------------------------------------------------------------------------
# Session helper
#
# SQLModel doesn't have a Flask extension. We open a fresh DB session for each
# request and close it when the request finishes. Flask's `g` object holds
# request-scoped state.
# ---------------------------------------------------------------------------

def get_db_session():
    if "db_session" not in g:
        g.db_session = Session(engine)
    return g.db_session


@app.teardown_appcontext
def close_db_session(exception=None):
    db_session = g.pop("db_session", None)
    if db_session is not None:
        db_session.close()


# ---------------------------------------------------------------------------
# Flask-Login setup
#
# Replaces the manual session["user_id"] pattern from Week 5. Flask-Login
# provides current_user globally, plus @login_required, login_user(),
# logout_user(). The user-loader callback restores `current_user` from
# the session cookie on every request.
# ---------------------------------------------------------------------------

login_manager = LoginManager(app)
login_manager.login_view = "login"  # where to redirect anonymous users


@login_manager.user_loader
def load_user(user_id):
    """Flask-Login calls this on every request to recover the user from the
    session cookie. user_id is whatever User.get_id() returned (a string)."""
    db = get_db_session()
    return db.get(User, int(user_id))


# ---------------------------------------------------------------------------
# Routes — your S3 static site
#
# Your S3 site lives at /site/. Populate the S3_content/ folder by running:
#   aws s3 sync s3://<your-bucket>/ S3_content/
# from the repo root. Then click "My Site" in the navbar.
#
# The home page is Flask-rendered and acts as the entry point: it has the
# navbar (Login/Register/About/My Site) and a brief landing message.
# ---------------------------------------------------------------------------

@app.route("/")
def home():
    return render_template("home.html")


@app.route("/site/")
def site_home():
    index_path = S3_CONTENT_DIR / "index.html"
    if not index_path.exists():
        # Friendly placeholder when the student hasn't synced yet.
        return render_template("placeholder.html"), 200
    return send_from_directory(S3_CONTENT_DIR, "index.html")


@app.route("/site/<path:filename>")
def serve_s3_content(filename):
    file_path = S3_CONTENT_DIR / filename
    if not file_path.exists() or not file_path.is_file():
        abort(404)
    return send_from_directory(S3_CONTENT_DIR, filename)


# ---------------------------------------------------------------------------
# Routes — authentication (Flask-rendered, not static)
# ---------------------------------------------------------------------------

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "GET":
        return render_template("register.html")

    # POST: create a new user.
    username = request.form.get("username", "").strip()
    password = request.form.get("password", "")

    if not username or not password:
        flash("Username and password are required.")
        return redirect(url_for("register"))

    db = get_db_session()
    existing = db.exec(select(User).where(User.username == username)).first()
    if existing is not None:
        flash("That username is already taken.")
        return redirect(url_for("register"))

    user = User(
        username=username,
        password_hash=generate_password_hash(password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    # Refactored from session["user_id"] = user.id — Flask-Login handles
    # the session cookie internally. Same effect, cleaner API.
    login_user(user)
    return redirect(url_for("home"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        return render_template("login.html")

    # POST: validate credentials.
    username = request.form.get("username", "").strip()
    password = request.form.get("password", "")

    db = get_db_session()
    user = db.exec(select(User).where(User.username == username)).first()

    if user is None or not check_password_hash(user.password_hash, password):
        flash("Invalid username or password.")
        return redirect(url_for("login"))

    login_user(user)
    return redirect(url_for("home"))


@app.route("/logout", methods=["POST"])
def logout():
    # logout_user() removes the user-related session keys cleanly.
    # If we had other session data (theme, language) it would survive.
    logout_user()
    return redirect(url_for("home"))


@app.route("/about")
def about():
    # Each team replaces this content with their own About page (see
    # the assignment instructions in README.md).
    return render_template("about.html")


# ---------------------------------------------------------------------------
# Cafe routes — Week 6 (Devon)
# CONTRACTS.md section 3
# ---------------------------------------------------------------------------

@app.route("/cafes")
def cafes_list():
    """Browse cafes. Optional filters: ?q=<location>, ?tags=wifi,outlets (AND)."""
    q = request.args.get("q", "").strip()
    tags_raw = request.args.get("tags", "").strip()
    requested_tags = [t.strip() for t in tags_raw.split(",") if t.strip()]

    db = get_db_session()

    # If a search query is present, hit Nominatim to populate the cache.
    if q:
        try:
            _populate_cafes_from_nominatim(q, db)
        except _NominatimError as e:
            flash(e.message)

    # Fetch cafes from DB. Default: 50 most recent.
    cafes = db.exec(select(Cafe).order_by(Cafe.created_at.desc()).limit(50)).all()

    # Compute aggregate tags + average stars for each cafe.
    cafe_tags = {}
    cafe_avg_stars = {}
    cafe_rating_counts = {}
    for cafe in cafes:
        ratings = db.exec(select(Rating).where(Rating.cafe_id == cafe.id)).all()
        tag_set = set()
        for r in ratings:
            tag_set.update(r.tags or [])
        cafe_tags[cafe.id] = sorted(tag_set)
        cafe_rating_counts[cafe.id] = len(ratings)
        cafe_avg_stars[cafe.id] = (
            round(sum(r.stars for r in ratings) / len(ratings), 1) if ratings else None
        )

    # AND-semantics tag filter
    if requested_tags:
        cafes = [c for c in cafes if all(t in cafe_tags[c.id] for t in requested_tags)]

    return render_template(
        "cafes_list.html",
        cafes=cafes,
        cafe_tags=cafe_tags,
        cafe_avg_stars=cafe_avg_stars,
        cafe_rating_counts=cafe_rating_counts,
        q=q,
        requested_tags=requested_tags,
        valid_tags=sorted(VALID_TAGS),
    )


@app.route("/cafes/<int:cafe_id>")
def cafe_detail(cafe_id):
    """Single cafe + its ratings (most recent first, capped 20)."""
    db = get_db_session()
    cafe = db.get(Cafe, cafe_id)
    if cafe is None:
        abort(404)

    ratings = db.exec(
        select(Rating).where(Rating.cafe_id == cafe_id).order_by(Rating.created_at.desc()).limit(20)
    ).all()

    # Map user_id → username for display (avoid N+1 by fetching all in one go)
    user_ids = list({r.user_id for r in ratings})
    users = db.exec(select(User).where(User.id.in_(user_ids))).all() if user_ids else []
    username_by_id = {u.id: u.username for u in users}

    # Aggregated tags (union across ratings) and average stars
    tag_set = set()
    for r in ratings:
        tag_set.update(r.tags or [])
    aggregate_tags = sorted(tag_set)
    avg_stars = round(sum(r.stars for r in ratings) / len(ratings), 1) if ratings else None

    # Has the current user already rated this cafe?
    user_rating = None
    if current_user.is_authenticated:
        user_rating = db.exec(
            select(Rating).where(Rating.cafe_id == cafe_id, Rating.user_id == current_user.id)
        ).first()

    return render_template(
        "cafe_detail.html",
        cafe=cafe,
        ratings=ratings,
        username_by_id=username_by_id,
        aggregate_tags=aggregate_tags,
        avg_stars=avg_stars,
        user_rating=user_rating,
        valid_tags=sorted(VALID_TAGS),
    )


@app.route("/cafes/<int:cafe_id>/rate", methods=["POST"])
@login_required
def cafe_rate(cafe_id):
    """Submit a new rating. If user already has one, redirect to edit form."""
    db = get_db_session()
    cafe = db.get(Cafe, cafe_id)
    if cafe is None:
        abort(404)

    # If the user already has a rating, send them to the edit form instead
    # of silently overwriting.
    existing = db.exec(
        select(Rating).where(Rating.cafe_id == cafe_id, Rating.user_id == current_user.id)
    ).first()
    if existing is not None:
        return redirect(url_for("cafe_edit_rating", cafe_id=cafe_id))

    # Validate stars
    try:
        stars = int(request.form.get("stars", "0"))
    except ValueError:
        stars = 0
    if not (1 <= stars <= 5):
        flash("Stars must be between 1 and 5.")
        return redirect(url_for("cafe_detail", cafe_id=cafe_id))

    # Validate tags. Forms with checkboxes send multiple `tags` values,
    # while tests sometimes send a single comma-separated string. Try the
    # multi-value list first; if it has only one item that contains a comma,
    # fall through to comma parsing.
    raw_tags = request.form.getlist("tags")
    if len(raw_tags) == 1 and "," in raw_tags[0]:
        raw_tags = raw_tags[0]
    try:
        tags = parse_and_validate_tags(raw_tags)
    except ValueError as e:
        flash(str(e))
        return redirect(url_for("cafe_detail", cafe_id=cafe_id))

    review = request.form.get("review", "").strip() or None

    rating = Rating(
        user_id=current_user.id,
        cafe_id=cafe_id,
        stars=stars,
        review=review,
        tags=tags,
    )
    db.add(rating)
    db.commit()
    flash("Rating saved.")
    return redirect(url_for("cafe_detail", cafe_id=cafe_id))


@app.route("/cafes/<int:cafe_id>/edit-rating", methods=["GET", "POST"])
@login_required
def cafe_edit_rating(cafe_id):
    """Edit (GET = form, POST = save) the current user's rating of this cafe.

    Per CONTRACTS.md: 404 if the cafe doesn't exist OR the user has no rating
    here. Same response either way — non-owner can't distinguish.
    """
    db = get_db_session()
    cafe = db.get(Cafe, cafe_id)
    if cafe is None:
        abort(404)

    rating = db.exec(
        select(Rating).where(Rating.cafe_id == cafe_id, Rating.user_id == current_user.id)
    ).first()
    if rating is None:
        abort(404)

    if request.method == "GET":
        return render_template(
            "edit_rating_form.html",
            cafe=cafe,
            rating=rating,
            valid_tags=sorted(VALID_TAGS),
        )

    # POST: validate and update in place.
    try:
        stars = int(request.form.get("stars", "0"))
    except ValueError:
        stars = 0
    if not (1 <= stars <= 5):
        flash("Stars must be between 1 and 5.")
        return redirect(url_for("cafe_edit_rating", cafe_id=cafe_id))

    raw_tags = request.form.getlist("tags")
    if len(raw_tags) == 1 and "," in raw_tags[0]:
        raw_tags = raw_tags[0]
    try:
        tags = parse_and_validate_tags(raw_tags)
    except ValueError as e:
        flash(str(e))
        return redirect(url_for("cafe_edit_rating", cafe_id=cafe_id))

    rating.stars = stars
    rating.review = request.form.get("review", "").strip() or None
    rating.tags = tags
    db.add(rating)
    db.commit()
    flash("Rating updated.")
    return redirect(url_for("cafe_detail", cafe_id=cafe_id))


@app.route("/cafes/<int:cafe_id>/delete-rating", methods=["POST"])
@login_required
def cafe_delete_rating(cafe_id):
    """Delete the current user's rating. 404 if no such rating."""
    db = get_db_session()
    rating = db.exec(
        select(Rating).where(Rating.cafe_id == cafe_id, Rating.user_id == current_user.id)
    ).first()
    if rating is None:
        abort(404)

    db.delete(rating)
    db.commit()
    flash("Rating deleted.")
    return redirect(url_for("cafe_detail", cafe_id=cafe_id))


# ---------------------------------------------------------------------------
# Internal API: Nominatim search proxy (CONTRACTS.md /api/cafes/search)
# ---------------------------------------------------------------------------

class _NominatimError(Exception):
    """Internal error raised when Nominatim fails. .code is the contract error
    string (rate_limited / timeout / upstream_invalid). .message is user-facing."""

    def __init__(self, code, message):
        self.code = code
        self.message = message
        super().__init__(message)


def _populate_cafes_from_nominatim(query, db):
    """Hit Nominatim, insert any new cafes into the DB. Raises _NominatimError on failure."""
    try:
        response = requests.get(
            "https://nominatim.openstreetmap.org/search",
            params={"q": query, "format": "json", "limit": 10},
            headers={"User-Agent": "StudySpot-Course506/1.0"},
            timeout=5,
        )
    except requests.Timeout:
        raise _NominatimError("timeout", "Search timed out. Try again in a moment.")
    except requests.RequestException:
        raise _NominatimError("upstream_invalid", "Search failed. Try again.")

    if response.status_code == 429:
        raise _NominatimError("rate_limited", "Search temporarily unavailable. Try again in a few seconds.")

    if response.status_code != 200:
        raise _NominatimError("upstream_invalid", "Search returned unexpected response.")

    try:
        results = response.json()
    except (json.JSONDecodeError, ValueError):
        raise _NominatimError("upstream_invalid", "Search returned malformed data.")

    if not isinstance(results, list):
        raise _NominatimError("upstream_invalid", "Search returned unexpected shape.")

    # Insert new cafes (lookup by osm_id). Don't filter by Nominatim category
    # in Week 6 — any result counts as a cafe-candidate.
    for item in results:
        osm_id = str(item.get("osm_id", ""))
        if not osm_id:
            continue
        existing = db.exec(select(Cafe).where(Cafe.osm_id == osm_id)).first()
        if existing is not None:
            continue
        try:
            lat = float(item.get("lat", 0))
            lon = float(item.get("lon", 0))
        except (TypeError, ValueError):
            continue
        cafe = Cafe(
            osm_id=osm_id,
            name=item.get("display_name", "Unknown")[:200],
            address=item.get("display_name", "")[:500] or None,
            lat=lat,
            lon=lon,
        )
        db.add(cafe)
    db.commit()


@app.route("/api/cafes/search")
def api_cafes_search():
    """JSON endpoint. Wraps Nominatim with the contract's error envelope."""
    q = request.args.get("q", "").strip()
    if not q:
        return jsonify({"results": [], "error": None}), 200

    db = get_db_session()
    try:
        _populate_cafes_from_nominatim(q, db)
    except _NominatimError as e:
        return jsonify({"results": [], "error": e.code, "message": e.message}), 503

    cafes = db.exec(select(Cafe).order_by(Cafe.created_at.desc()).limit(10)).all()
    return jsonify({
        "results": [
            {"id": c.id, "name": c.name, "address": c.address, "lat": c.lat, "lon": c.lon}
            for c in cafes
        ],
        "error": None,
    }), 200


# ---------------------------------------------------------------------------
# First-run schema creation
# ---------------------------------------------------------------------------

# In production you'd use a migration tool (Alembic) instead.
# For Week 5, this is enough — it creates tables if they don't exist.
SQLModel.metadata.create_all(engine)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
