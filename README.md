# StudySpot — Brew Crew (Worked Example for Course 506 Week 6)

This repo is a worked example. The fictional team **Brew Crew** (Maya, Devon, Priya, Jamal) is building **StudySpot** — a cafe finder for students. This repo is what their team's repo *should look like* by Saturday of Week 6, with the full week's work captured as a sequence of commits.

You can browse the finished state on `main`, or step through the work commit-by-commit to see how it unfolded.

---

## How to read this repo

Two ways:

### 1. Walk the commits in order (recommended)

```bash
git log --oneline --reverse
```

You'll see ~12 commits, each with an author and a focused message. They tell the story of the week:

| # | Author | What |
|---|---|---|
| 0 | Course Staff | Week 5 starting point — the skeleton from `week_5_506_starter` |
| 1 | Maya | Week 6 contracts — coord-LLM session output (CONTRACTS.md, transcript, 4 failing test files) |
| 2 | Jamal | Cafe and Rating models + tag validation |
| 3 | Jamal | Refactor auth to Flask-Login |
| 4 | Jamal | Contract revision: fix Flask-Login init check |
| 5 | Devon | Cafe list + Nominatim search proxy |
| 6 | Devon | GET /cafes/<id> detail route |
| 7 | Devon | Rate, edit-rating, delete-rating routes |
| 8 | Priya | Add cafes_list.html + Cafes nav link |
| 9 | Priya | Add cafe_detail.html with embedded rate form |
| 10 | Priya | Add edit_rating_form.html |
| 11 | Maya | Remove obsolete Week 5 auth test (integration cleanup) |
| 12 | Course Staff | Worked-example README |

To see each commit's full message and changes:

```bash
git show <commit-hash>
```

The commit messages are deliberately verbose. Each one explains *what* the change is, *why* it's structured that way, *what's not in this commit and why*, and *what tests should now pass*. Read them.

### 2. Jump to checkpoints via tags

```bash
git tag                       # see all tags
git checkout v1-contracts     # Tuesday EOD: Maya's PR landed; everything else fails
git checkout v2-schema-and-auth   # Wednesday EOD: Jamal's slice complete
git checkout v3-server-side   # Thursday: Devon's slice complete
git checkout v4-frontend      # Friday: Priya's slice complete
git checkout v5-complete      # Saturday morning: all 24 tests passing
git checkout main             # back to the tip
```

Five tags marking the major checkpoints. Each is a state you can run.

### 3. See the whole week as one diff

```bash
git diff v1-contracts..v5-complete -- app.py
git diff v1-contracts..v5-complete -- templates/
```

Useful when you've attempted your own slice and want to compare your code to the reference.

---

## Reading order for the contract artifacts

Three documents live in the repo root. They're meant to be read in this order:

1. **`ABOUT.md`** — Brew Crew's About page from end of Week 5. Notice the explicit "What we still need to figure out" section at the bottom — modeling that gaps in your About page are *expected*, and resolving them is the coord-LLM session's job.

2. **`coord_session.md`** — annotated transcript of Maya's ~45-minute LLM session. Notice four things:
   - The LLM surfaces ambiguities before generating contracts
   - The coordinator pings teammates mid-session (Slack pings to Devon and Priya)
   - The coordinator pushes back when the LLM is wrong (the 403→404 ownership moment)
   - The session produces tests, not just a document

3. **`CONTRACTS.md`** — what came out of the session. Notice the "Known limitations (deliberate)" section. Modeling that scope-bounding is part of contracting.

---

## Things to notice

The five things to pattern-match for your own team's work:

1. **The About page has explicit gaps.** "What we still need to figure out" is its own section. The coord-LLM session exists *because* the About page is incomplete. If your About page is too perfect, your session has nothing to do.

2. **The LLM surfaces gaps before generating contracts.** A session that opens with "here's the contract" bypassed the work. Yours should start with the LLM asking questions about your About page.

3. **The coordinator routes questions to teammates.** Maya didn't decide tags alone. The coordinator surfaces questions and routes them to the right person, doesn't answer everything herself.

4. **The coordinator pushes back when the LLM is wrong.** The 403/404 moment in `coord_session.md` matters. If your transcript doesn't have at least one moment of pushback, you weren't paying attention.

5. **Contracts produce executable tests.** `CONTRACTS.md` alone is paperwork. The four test files committed by Maya in commit 1 are what makes the contract real. Each role's job is to make their tests go green.

Bonus thing to notice that emerges from the commit log itself:

6. **Contract revisions happen.** Commit 4 is Jamal noticing that Maya's test for `app.extensions["login_manager"]` was based on a wrong assumption about Flask-Login internals. Instead of silently working around it, Jamal opened a small "Contract revision" PR that updated the test to use the correct API. **This is the right way.** When you find a contract bug mid-week, raise it in a coordinated PR — don't silently change your code to make a wrong test pass.

---

## What's intentionally not here

- **The implementation isn't perfect.** Several limitations are documented in `CONTRACTS.md` section 6: cafes are never refreshed from Nominatim, no pagination on the cafe detail page, no CSRF tokens, etc. These are deliberate scope choices for Week 6.

- **There's no React or AJAX.** All forms are traditional Flask form submissions. AJAX is a Week 7+ topic.

- **The coordinator did one big LLM session, not many.** Maya's transcript is one ~45-minute session. In practice you might run multiple shorter sessions; this example shows one long one for clarity.

- **There's no Saturday demo recording.** The `Saturday demo script` section in `CONTRACTS.md` describes what the team would walk a TA through; a real team would actually do this on Saturday morning. We can't fake the demo, only the artifacts that lead to it.

---

## Running it

The app boots from the Week 5 skeleton — same commands:

```bash
docker compose up -d
docker compose exec app pytest -v    # 24 passing on main
```

To exercise the cafe finder live, register an account and visit:

```
http://localhost:5000/cafes?q=Vancouver%2C+BC
```

Nominatim returns live results (rate-limited to 1 req/sec — be gentle in demos).

---

## Suggested classroom usage

For instructors:

1. **During Saturday Week 5 lecture**, point at `git checkout v1-contracts` and walk the file structure: ABOUT.md, CONTRACTS.md, coord_session.md, the four test files. This is what students should produce by Tuesday EOD.

2. **During Saturday Week 6 lecture**, walk `coord_session.md` live as a model. Show how Maya pushed back on the LLM, pinged teammates, produced executable artifacts.

3. **During Week 6 demo**, walk the commit log. Show one commit per role. The Flask-Login refactor commit (3) is particularly demo-able — `git show 238aede -- app.py` shows the diff between raw session and Flask-Login.

4. **Release this repo to students after Friday EOD** — or release `v1-contracts` earlier and `v5-complete` later. Don't release `v5-complete` before Friday; the point is students attempt their own work first.

For students:

1. **At start of Week 6**: `git checkout v1-contracts`. Read ABOUT.md, CONTRACTS.md, coord_session.md. This is the model.
2. **During Week 6**: stay on `main` of *your own team's repo*. Don't look at this repo's `complete` state.
3. **After Friday EOD**: `git checkout v5-complete` here, compare to your own team's work. Use `git diff` to see the differences.

---

## Background

Brew Crew is fictional. Their project (StudySpot) and team members (Maya, Devon, Priya, Jamal) are made up for teaching purposes. The technical artifacts (`app.py`, the templates, the test files) are real, runnable code — pytest passes, Nominatim API works, login works.

If you copy from this repo for your own team's work, you're missing the point. The skill is producing your team's contract for your team's project — not implementing StudySpot. Cafe finders aren't on the list of seven project types. Your project is something different.
# study_spot
