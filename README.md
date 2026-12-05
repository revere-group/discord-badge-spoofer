# discord-auto-badge-spoofer

an automated version of the original discord-badge-spoofer by revere group - inflates your discord profile badges.

currently only supports **windows 10/11 (using task scheduler)** - **linux and macos** support coming in later updates.

please note: this is **not an original or new version of the project made by revere group** - this is an **independantly modified and simplified version and all credits go to revere group for their findings/original repository.**

## join https://discord.gg/solasity for support

**how it works:** discord's analytics endpoint (`/api/v9/science`) tracks what games you play and how long you play them. this tool posts the same events the real client does (`launch_game` and `running_game_heartbeat`), but with custom hours and game lists. discord accepts the events (`204`) and they do show up in your badges.

**status:** on november 2026 discord patched the ability to spoof hours without limitations - game variety spoofing remains untouched. this version of discord-badge-spoofer attempts to **simplify and automate** the known and tested discord limit of max hours added per day, which is 24 hours per day.

**important:** this violates discord's tos. use it on accounts you're comfortable losing.

**sub-important note:** this modified version of the script *will* give you **max games (~10468).** please bare that in mind before using this script. Myself and revere group will not be held liable for failure to read this notice.

## setup

no dependencies - pure python stdlib (needs python 3.10+) - download python: https://www.python.org/downloads/

1. run it:
   ```
   python config.py
   ```

2. first run asks for your discord account token. paste it and it gets saved to `config_state.json` (reused after that and stored/sent to `science_state.json`). the analytics token is fetched automatically from `GET /users/@me?with_analytics_token=true`.

3. you also need a cookie (`cf_clearance`). on every run it'll ask for one. grab the full `cookie` header from any `/science` request in devtools (network tab). it gets saved to `science_state.json`.

## how auth works

- `token` - your account token, entered on first run, saved to `config_state.json` and passed later to `science_state.json` per run
- `analytics_token` - fetched from `GET /users/@me?with_analytics_token=true`
- `super_props` / heartbeat / launch ids - generated automatically
- `cookie` (cf_clearance) - pasted by hand

**badges update on discord's analytics cycle (1-3 days), so don't expect to see results right away.**



## disclaimer

this breaks discord's terms of service. use it on accounts you're fine losing.
provided as-is with no warranty.

## license

released under the mit license. see [LICENSE](LICENSE).
