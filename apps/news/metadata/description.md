# News

The day's **Watch list** (new things from the people and projects you follow) and **News** (the few headlines worth
knowing), each with its link, plus the list of sources being watched. Step back through earlier days with the arrows.
Tap **Reply** on a story to open a new, unsent Chats draft with that story attached, so you can ask your agent about it.

News keeps every day it is given and remembers every story it has shown, so a story never comes back the next morning,
and a story or topic you are tired of can be retired without unfollowing the person. The Morning Report reads its Watch
list and News sections from `GET /api/report` (shared report-section format, ids `news.watch` and `news.headlines`).

News does not fetch or summarise anything itself and makes no paid or model calls: your morning collection job sends
it the day's chosen stories (`POST /api/ingest`, box-only). Until something is sent, the screen says so.
