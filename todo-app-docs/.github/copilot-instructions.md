# Copilot Instructions

## Design System

- **Primary color:** `#1E64C8`
- **Font:** Rubik
- **Corner radius:** `8px` for buttons and interactive controls
- **Spacing scale:** `4px` (`--spacing-xs`), `8px` (`--spacing-sm`), `16px` (`--spacing-md`), `24px` (`--spacing-lg`)
- Use CSS logical properties for spacing and layout so both RTL and LTR languages remain supported.

## UI Rules

- Keep the interface compact and readable.
- Use the primary blue for primary actions and the active language option.
- Apply `8px` rounded corners to buttons and language controls.
- Use the Rubik font for the application UI.
- Preserve text direction support: root direction must change by language, and user-entered task text must use `dir="auto"`.
- Keep all user-facing text in `i18n.py` and require matching Hebrew and English keys.
- Use POST for state-changing task actions.

## Decisions

- The primary UI color is blue (`#1E64C8`).
- The UI font is Rubik.
- Buttons and other rounded controls use an `8px` corner radius.
- Hebrew and English are supported; Hebrew is the default.
- The language switcher is placed at the top of the page.
- The selected language is stored in the session.
- Hebrew uses RTL and English uses LTR.
- The application remains server-rendered with Flask and Jinja2.
- SQLite remains the task data store.

## Warnings

- Never remove the `dir` attribute from the `<html>` tag.
