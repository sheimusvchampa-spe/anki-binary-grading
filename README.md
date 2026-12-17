# Anki Binary Grading

![Version](https://img.shields.io/badge/version-1.0.1-blue)
![License](https://img.shields.io/badge/license-AGPL--3.0-green)
![Platform](https://img.shields.io/badge/platform-Anki%20Desktop-orange)

**Version 1.0.1** · Anki Desktop

A lightweight add-on that automatically evaluates native typed answers and maps them to two native Anki ratings: **Again (1)** for an incorrect answer and **Good (3)** for a correct answer.

## Features

- Deterministic, strict comparison of answers in `{{type:Field}}` cards.
- Optional tolerance of initial-letter capitalization.
- Per-deck activation, including descendants of selected parent decks.
- Native character-by-character comparison and card presentation preserved.
- Compact result badge in the bottom bar and one Continue button.
- Explicit confirmation before recording a review; no automatic advance.
- No external dependencies, AI, telemetry, or additional database.

## Installation and configuration

### AnkiWeb (recommended)

**AnkiWeb download code: `838323553`**

[Download from AnkiWeb](https://ankiweb.net/shared/info/838323553)

1. Open Anki Desktop and go to Tools > Add-ons > Get Add-ons.
2. Enter `838323553` and install the add-on.
3. Restart Anki.

### Manual installation

Download `Anki_Binary_Grading_v1.0.1.ankiaddon` from the [GitHub releases page](https://github.com/sheimusvchampa-spe/anki-binary-grading/releases). In Anki Desktop, choose Tools > Add-ons > Install from file, select the package, and restart Anki.

Open Tools > Add-ons > Anki Binary Grading > Config. Enable binary grading, choose the desired decks, and optionally ignore initial capitalization. The add-on is disabled by default. The card's home deck determines eligibility. Exit review before changing settings. Disable native auto-advance for binary grading.

The initial release uses Spanish interface labels: `Respuesta correcta` (Correct answer), `Respuesta incorrecta` (Incorrect answer), and `Continuar` (Continue).

## Review flow

1. Type an answer and press Enter (or use Show Answer).
2. Inspect Anki's native comparison and the add-on's result badge.
3. Press Enter again or click Continue to submit the computed native rating.

Cards without a supported native typed field, decks outside the selection, and invalid or ambiguous captures fall back to native review. Space and manual rating shortcuts do not confirm an active binary result.

## Comparison rules

Leading/trailing whitespace and Unicode canonical equivalents (NFC) are normalized. The first alphabetic character's case may be ignored. All other capitalization, accents, punctuation, internal whitespace and characters must match exactly. Empty answers are incorrect. No partial credit or alternate-answer matching is provided. For rich expected fields, Anki's own HTML-to-text processing applies; unsupported extraction falls back to native review.

| Expected | Typed | Result (initial case ignored) |
|---|---|---|
| nous sommes | Nous sommes | Good (3) |
| nous sommes | nous Sommes | Again (1) |
| être | etre | Again (1) |
| j'aime | j’aime | Again (1) |
| bonjour | bonjour. | Again (1) |

## Scheduling and privacy

The add-on delegates rating to Anki's native reviewer. It does not directly change FSRS parameters, desired retention, memory states, intervals, scheduling equations, historical reviews, or database schema. Reducing four ratings to two removes information about perceived effort and may change future scheduling; identical FSRS outcomes are not guaranteed. Answers and keystrokes are not logged or transmitted by this add-on.

## Compatibility and limitations

- Tested in personal use on Windows, Anki Desktop 26.09.5 and 26.11 (Qt6). Other versions, macOS and Linux have not been validated. Mobile and web reviews are not supported.
- Uses private reviewer APIs; future Anki releases may require changes.
- Native comparison can highlight a difference that the binary policy accepts (e.g., initial case). The bottom badge determines the submitted rating.
- Cards whose custom rendering hides or replaces the native comparison may fall back to native behavior or require another confirmation. Multiple native typed fields are not supported.
- Compatibility with external review controllers and third-party add-ons is not exhaustively tested. Direct external native method calls are not intentionally intercepted.
- If migrating from a local development copy to an AnkiWeb copy, avoid running both simultaneously. Reapply deck selection in the new copy if necessary.

## Development

Run `python test_binary.py` for deterministic and simulated reviewer tests. These do not exercise real Qt or the FSRS scheduler. See [CHANGELOG.md](CHANGELOG.md) and [config.md](config.md).

## License

GNU Affero General Public License v3.0 or later (AGPL-3.0-or-later). See [LICENSE](LICENSE).

Developed by Samuel Vargas. Copyright (c) 2026 Samuel Vargas.
