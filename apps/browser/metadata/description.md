# Browser

A clean public-page Reader and metadata-only Reading list, with private Chrome tools for agent tasks.

For “add this to my reading list”, use this app's private MCP `reading_list_add` with `{"url":"<public URL>"}`, then verify it with `reading_list_list`. Resolve this installation's Browser MCP endpoint from the app registry. `SKILL.md` ships the exact JSON-RPC and private HTTP calls. Owner UI and agents use the same safe metadata path; article bodies and cookies are never saved. The portable named `reading-list` volume survives updates; WAM rewrites it to the app's backup-covered `volumes/reading-list` directory.
