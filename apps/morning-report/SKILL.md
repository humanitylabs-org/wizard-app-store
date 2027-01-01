---
name: morning-report
description: Use when reading or saving the owner's morning report.
version: 0.3.0
author: Hermes Agent
license: MIT
platforms: [linux, macos]
metadata:
  hermes:
    tags: [morning-report, briefing, reports]
    related_skills: []
---
# Morning Report

Each edition comes with a `link` that opens exactly that day in the app. When you mention an edition, give it as a Markdown link, copied exactly.

Reader for the owner's dated morning reports. `reports_list` returns dates newest first with which formats exist; `report_read` returns one report's Markdown (omit `date` for the latest). The app never makes reports; the owner's scheduled briefing job does that. Quote report text literally and report the exact app error if a call fails.

## Making an edition: the owner's day and time zone

Call `report_day` first, every time. It gives the owner's `date`, `time_zone` and the ready `generated_line`.

- Use `date` for the edition and its title, and `generated_line` under the title.
- Use `time_zone` for the calendar day in Today, as `tz=` when you ask an app for `api/report`, and for every time you write.
- A script on this machine gets the same from `GET /api/day`, or the zone alone from `~/.wizard-os/owner-clock.json`. Never write a city or zone into a script.
- The daily job belongs in Wizard's own schedule without a `timezone`, so it follows the owner. When he moves or travels, change the zone once with `wizard_time_zone`; never move the job by hand.
- When `report_save` answers with `notes`, the report was made in another zone: fix the script that made it and save again.

## Saving an edition

`report_save {date, markdown, pdf_base64, final}` puts an edition where the app reads it (Files > Reports/morning-report).

- Send `markdown` and `pdf_base64` together. Without the PDF, the date's earlier PDF stays (`pdf_from_earlier_save: true`).
- `final: false` for an early draft, `final: true` when it is finished. A draft never replaces a final edition.
- Saving a date again replaces it. The answer lists what is saved now: check that `saved.pdf` is true when you sent one.
- One call can be 4 MB in all, so a PDF of about 2.9 MB.
- Never type a PDF's base64 yourself. In a script, read the file, encode it, and POST one JSON-RPC `tools/call` for `morning_report__report_save` to the `wizard` MCP server in your config (same URL and Authorization header, `Accept: application/json, text/event-stream`).
