---
name: feedback
description: Use when the owner reports a bug or something broken in Wizard, asks for a feature or idea, or checks his feedback.
version: 0.3.6
author: Humanity Labs, Hermes Agent
license: MIT
platforms: [linux, macos]
metadata:
  hermes:
    tags: [feedback, bugs, requests, features, wizard problem]
    related_skills: [wizard-guide]
---
# Feedback

The Feedback app files the owner's bug reports and requests for WizardOS and shows how each is doing, in plain words.
The owner tells you; you file it. The Feedback app (pinned on the left rail) is where he checks the status, not where he
has to write it.

## When the owner reports a bug or asks for a feature

1. File it with `feedback_send` in the same turn. His telling you is the request to send it; don't make him open Feedback
   or write it again. Only ask first if you can't tell what is broken or what he wants (one short question).
2. Add useful context in plain words, kept short (about 15 lines at most):
   - his words first (the first sentence becomes the title, so make it say what is broken or wanted);
   - what happened and what he expected, the steps if known, what you already tried and what each did;
   - the WizardOS version (`release` in `~/.wizard-os/release.json`, or Settings › About & updates) and the device
     (phone or computer, system, browser or app).
   Never include private content: no messages, chat text, file names or contents, names, emails, addresses, links to
   his box, passwords, keys or tokens. Describe instead ("a pinned chat", "a photo upload").
3. Tell him in one line it was sent, with `item.link` from the answer as a Markdown link, copied exactly (e.g.
   `[See the report](<link>)`): one tap opens that report, and he can check its status in **Feedback** any time. Two reports,
   two links. Claim it was
   sent only when `feedback_send` returned without an error.

A bug is something in WizardOS that does not work as it should; try a safe fix first if you can (see the `wizard-guide`
skill), and file it once two tries fail or when he just wants it reported.

## Tools

- `feedback_send(kind, text)`: kind `bug` (something's broken) or `feature` (something new; `idea` also works). It is
  filed as the owner's GitHub account, or, when the owner is not signed in or not on the team, through the Wizard relay,
  where a person on the team reviews it first. Never claim it was sent if the tool returned an error.
- `feedback_list()`: the owner's own feedback, newest first: `id`, `title`, `kind` (bug/idea), `status` (one plain line,
  e.g. "Coming up — in line to be built", "Done ✓ · 10 Nov", "Declined by the team · 11 Nov, 9:52"). Read it to the
  owner as is.
- `feedback_get(id)`: one item: full text, a dated timeline in `steps` (Received → Being built → Being tested → Done),
  `note` + `team_note` when the team declined it (`team_note.text` is the reason the reviewer wrote — read it as "From the team: …"; the kind can change when the team approves it as the other kind), and `comments` from people on the team.

When he asks how his feedback is doing, use `feedback_list` / `feedback_get`, and remind him Feedback on the left shows
the same.

Every item has a `link` that opens exactly that one in Feedback. Whenever you mention one, give its link, not just the app.

Never ask the owner for a GitHub token or password. If a tool says to sign in, tell the owner: open **Feedback** and tap
**Sign in with GitHub**. If it says feedback from outside the team opens soon, say exactly that. Do not mention repo
names, labels or PR numbers to the owner. Never run wam or docker to reach this app; use the tools above.
