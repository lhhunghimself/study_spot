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

import os
from datetime import datetime, timezone
from pathlib import Path
from flask import (
    Flask, render_template, request, redirect, url_for, session, flash, g,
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
