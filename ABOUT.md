# Brew Crew — Project About

*This is the team's About page committed at the end of Week 5. It's the input to the Week 6 coordinator-LLM session. The eight sections match the Week 5 assignment template; details are at the level of specificity our previous course required.*

---

## 1. Project name + pitch

**StudySpot** — a web app for finding cafes that are good for studying. Users can search nearby cafes, see how other students have rated them for studying (separate from food reviews), and add their own ratings and notes about wifi, outlets, noise, and hours. Like Yelp, but the only thing that matters is whether you can finish a problem set there.

## 2. Team members + roles

| Member | Role |
|---|---|
| Maya | Coordinator |
| Devon | Server-side |
| Priya | Client-side |
| Jamal | DB-and-security |

We rotate the coordinator role weekly starting Week 7.

## 3. Project type

**Custom** — closest to "review/rating site" from the Week 4 lecture's seven types, but scoped specifically to study suitability. Not a clone of any existing app; we couldn't find one that filters cafes by study-friendliness specifically.

## 4. Endpoints planned

| Method | Path | What it does |
|---|---|---|
| `GET` | `/` | Skeleton home (untouched) |
| `GET` | `/site/` | Personal S3 site (untouched) |
| `GET` | `/cafes` | List/search cafes by location |
| `GET` | `/cafes/<id>` | View a single cafe + all its ratings |
| `POST` | `/cafes/<id>/rate` | Submit a new rating |
| `GET` | `/cafes/<id>/edit-rating` | Edit your own rating (form) |
| `POST` | `/cafes/<id>/edit-rating` | Save edited rating |
| `POST` | `/cafes/<id>/delete-rating` | Delete your own rating |
| `GET` | `/api/cafes/search?q=<location>` | Internal API: search via OpenStreetMap |
| `GET`/`POST` | `/login`, `/register`, `/logout` | Auth (from skeleton) |

Users must be logged in to rate, edit, or delete. Anonymous users can browse and view.

## 5. Web-based data source

**OpenStreetMap Nominatim API** — `https://nominatim.openstreetmap.org/search`.

- Free, no API key required
- Rate limit: 1 request per second per IP (their usage policy is strict on this)
- Returns JSON: place name, address, lat/lon, OSM ID, category
- We'll search for cafes by location string ("Vancouver, BC" or a postal code)
- Plan: cache results in our own `cafes` table so we're not re-hitting Nominatim on every page load

## 6. Schema sketch

**users** (already in skeleton)
- id (PK)
- username (unique)
- password_hash
- created_at

**cafes** (new — caches Nominatim results)
- id (PK)
- osm_id (unique — the OpenStreetMap ID, lets us re-find a cafe across searches)
- name
- address
- lat, lon
- created_at (when we first saw this cafe)

**ratings** (new)
- id (PK)
- user_id (FK → users)
- cafe_id (FK → cafes)
- stars (1–5)
- review (short text)
- tags (a list of attributes like "wifi", "outlets", "quiet" — exact set TBD)
- created_at

A user can have at most one rating per cafe (unique on `user_id, cafe_id`). Editing replaces the existing one rather than creating a new one.

## 7. Link to S3 bucket

Each member's S3 bucket from Week 5 stays as their personal `/site/`. No team-shared S3 bucket — we don't need one for this project since the cafe data is in Postgres.

## 8. Link to GitHub org

[github.com/brew-crew-506](https://github.com/brew-crew-506) — main project repo will be `studyspot`. Each member also has a personal copy of the Week 5 skeleton; project work happens in the team repo on feature branches.

---

## What we still need to figure out

A few things we're aware are vague — coordinator's first job in Week 6 is to settle these in the LLM session:

- **What exactly is the tag set?** We said "wifi, outlets, quiet" but haven't locked it down. Free-form text? A fixed enum? Multi-select checkboxes? Probably enum, but how many and which.
- **How do we show ratings?** Average stars + count? Recent reviews first? Filter by tag? We have ideas, not decisions.
- **What happens when Nominatim is rate-limited or down?** We need to handle the "search timed out" case. Probably show an error and let the user try again, but the exact UX is open.
- **Ownership enforcement** — we said only your own rating can be edited/deleted, but we haven't specified what error a user sees when they try to edit someone else's. 403? Silent redirect? Flash message?

The Week 6 coordinator session is where these get nailed down.
