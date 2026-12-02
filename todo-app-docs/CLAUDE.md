# CLAUDE.md

Guidance for Claude Code when working in this repository.

## Project

A small Todo web app with a Hebrew (RTL) user interface.

## Tech Stack

- **Backend:** Python 3 + Flask (server-rendered Jinja2 templates)
- **Database:** SQLite (file at `instance/todo.db`, created on first run)
- **Frontend:** Plain HTML + CSS (no JS framework)
- **Tests:** pytest

## Project Structure

```
app.py              Flask app and routes
db.py               SQLite connection helpers + `flask init-db` command
schema.sql          Database schema
i18n.py             Hebrew/English UI strings
templates/          Jinja2 templates (base.html sets lang and language-specific dir)
static/style.css    Styles (uses CSS logical properties)
tests/              pytest tests
```

## Commands

```bash
pip install -r requirements.txt
flask --app app init-db     # create / reset the database
flask --app app run --debug # run dev server on http://127.0.0.1:5000
pytest                      # run tests
```

## Database Schema

Table `tasks`:

| Column       | Type    | Constraints                                   |
|--------------|---------|-----------------------------------------------|
| `id`         | INTEGER | PRIMARY KEY AUTOINCREMENT                     |
| `title`      | TEXT    | NOT NULL                                      |
| `done`       | INTEGER | NOT NULL, DEFAULT 0, CHECK (done IN (0, 1))   |
| `created_at` | TEXT    | NOT NULL, DEFAULT `datetime('now')` (UTC)     |

The source of truth is `schema.sql`. Any schema change must update both `schema.sql` and this table.

## Project Rules

- Keep the stack minimal: Flask + SQLite + plain HTML/CSS. Do not add new dependencies without a clear reason.
- Always use parameterized SQL queries (`?` placeholders). Never build SQL with string formatting.
- All user-facing text goes through `i18n.py` (`t('key')` in templates). Every key must exist in **both** `he` and `en`.
- Layout must work in RTL: use CSS logical properties (`margin-inline-start`, `padding-inline`, `text-align: start`) instead of `left`/`right`.
- User-entered text (e.g. task titles) is rendered with `dir="auto"` so mixed Hebrew/English displays correctly.
- State-changing actions use POST, never GET (language switching is the only exception — it changes only the session).
- Add or update tests in `tests/` for any change in behavior, and run `pytest` before finishing.
- Code, comments, and this file are written in English; UI strings are in Hebrew and English.

## Decisions

1. **Backend is Python Flask.**
2. **Database is SQLite**, with a single `tasks` table (`id`, `title`, `done`, `created_at`).
3. **The UI must be RTL.** `dir="rtl"` is set on the root `<html>` element in `templates/base.html`.
4. **Supported languages are Hebrew and English.** Hebrew is the default; the selected language is stored in the session (`/lang/<he|en>`).

## Warnings

- ⚠️ **Do not change the auth logic without tests.** Any change to authentication/authorization code must come with tests that cover it, and those tests must pass. (Note: the app has no auth yet — this rule applies as soon as auth is added.)
- Do not commit the SQLite database file or the `instance/` folder.
- `SECRET_KEY` has an insecure development default; set the `SECRET_KEY` environment variable in any non-local environment.
