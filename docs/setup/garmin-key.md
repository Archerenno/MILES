# Garmin API key (ML-50)

**Status: not used yet.** MILES reads the two settings below, but nothing pulls from Garmin so far.

Everything goes in gitignored locations. Never paste the key into chat, issues, PRs, code or tests.

| What | Where |
|---|---|
| Garmin API key | `.env`: `MILES_GARMIN_API_KEY` |
| Its expiry date (optional) | `.env`: `MILES_GARMIN_KEY_EXPIRES` |

**The key can read more than runs.** It also reads sleep, weight and other health data, and Garmin documents no narrower key. Treat it like a password.

## Getting the key into MILES

Do all of this on the same day.

1. Open <https://connect.garmin.com/app/settings/personalApiToken> and sign in. Making a key means accepting Garmin's terms for the Personal API.
2. Create a key, choose the **one year** lifetime and copy it. Garmin shows it only once.
3. Paste it into `.env` at the repo root, after `MILES_GARMIN_API_KEY=` (with your key, not this invented one):
   ```text
   MILES_GARMIN_API_KEY=invented-key-000
   ```
   If your `.env` has no such line, add it. If there is no `.env` yet, create it first: `cp .env.example .env`.
4. Restart MILES. Settings are read once, at start.

## The expiry date

Leave `MILES_GARMIN_KEY_EXPIRES` empty if you followed the steps above. Garmin doesn't tell MILES when a key expires, so MILES will assume one year. Fill it in only if that would be wrong (a shorter lifetime, or a key pasted in days after you made it). Use the date Garmin Connect shows, as `YYYY-MM-DD`. A value that isn't a date stops MILES from starting.

Garmin emails you about a week before the key expires.

## Deleting the key

Open the same page as in step 1 and delete the key. That also stops any access already granted with it. Then empty both lines in `.env` and restart MILES.
