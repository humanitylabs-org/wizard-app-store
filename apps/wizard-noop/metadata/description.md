# NOOP

[NOOP](https://github.com/ryanbr/noop) is a free, offline companion app for WHOOP straps: it talks to the strap over
Bluetooth and computes Charge (recovery), Effort (strain), sleep and workouts on the phone. Its Experimental
**Self-hosted push** (Android) sends that data one-way to an endpoint you own. This app is that endpoint.

The screen shows the Endpoint URL and a bearer token, each with a Copy button. In NOOP: Settings › Advanced ›
Self-hosted push, paste both, Save destination, Test connection, Enable automatic export, Export now. Your phone
reaches the box over Tailscale (HTTPS through the private-access address); the token is the only credential.

The app accepts all 12 data types NOOP can send (protocol 1.0, gzip NDJSON, exact acknowledgements, idempotent
retries): day metrics, sleep sessions, workouts and journal answers as atomic 14-day window replacements, and heart-rate,
beat-to-beat, blood-oxygen, skin-temperature, breathing and motion samples, strap battery and strap events as appended
records. Raw samples are kept 30 days (battery, events and journal a year) so storage stays bounded. The screen shows
the strap's latest battery level. It offers the copy, read-only and box-only, to other apps through the `health-data` spot (contract
`wizard.health-data/1`, see `docs/health-data-contract.md`); Health shows it as its own source next to WHOOP.
Charge maps to readiness. The day's activity is a standard measure worked out here from the strap's raw heart rate,
not a strain score: moderate (40-59 % of heart-rate reserve) and vigorous (60 %+) minutes, vigorous counted double as
the WHO does, against the WHO goal of 150 a week (22 a day). Resting HR is that night's from NOOP; max HR is yours from
Settings (or 208 - 0.7 x age). NOOP's own Effort score is still kept alongside, and a rough VO2max estimate
(15.3 x max HR / resting HR) rides along for Health.

Settings › Delete received data wipes the copy and starts a new receiver state, so NOOP resends the last 14 days.
