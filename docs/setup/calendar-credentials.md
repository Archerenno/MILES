# Calendar credentials (ML-07)

**Status: deferred.** These aren't set up yet. ML-07 (#5) can be built and tested with mocked providers without them. Do this before using MILES with real calendar data.

Everything goes in gitignored locations. Never paste the values into chat, issues, PRs, code or tests.

| What | Where |
|---|---|
| Google OAuth client JSON | `private/secrets/google_oauth_client.json` |
| Google token (created by MILES) | `private/secrets/google_token.json` |
| Apple ID email | `.env`: `MILES_ICLOUD_USERNAME` |
| iCloud app-specific password | `.env`: `MILES_ICLOUD_APP_PASSWORD` |

## Google Calendar (ARRO work)

1. Open the Google Cloud console, signed in with the ARRO account, and create a project.
2. Enable the **Google Calendar API**.
3. Configure the OAuth consent screen:
   - Choose **Internal** if ARRO is a Google Workspace org. This avoids app verification and token expiry.
   - With **External** in "Testing" status, refresh tokens expire after 7 days. Either add yourself as a test user and accept re-consenting weekly, or publish the app (it shows an "unverified app" warning that you can click through for your own use).
   - If the ARRO admin restricts third-party apps, you need their approval.
4. Create an **OAuth client ID** of type **Desktop app**. Download the JSON and save it as `private/secrets/google_oauth_client.json`, unedited. MILES refuses a **Web application** client file, or one that names addresses other than Google's.
5. Restart MILES so that it finds the file, then sign in. The button in the Calendar section isn't built yet (T22 of ML-07), so for now run this in Git Bash while MILES runs: `curl --json "{}" http://127.0.0.1:8765/api/calendar/google/sign-in`. Your default browser opens. Agree within 5 minutes (scope: `calendar.readonly`). MILES saves the token to `private/secrets/google_token.json` and pulls Google at once. If it didn't finish, `/api/calendar/status` shows `"sign_in_failed":true`; run the command again.
6. The token file is a full credential. To withdraw it, remove MILES's access in the Google account's third-party connections, then delete the file.

## iCloud Calendar (personal)

1. Go to account.apple.com → **Sign-In and Security** → **App-Specific Passwords**, and create one named "MILES".
2. Add to `.env` at the repo root:
   ```
   MILES_ICLOUD_USERNAME=your-apple-id-email
   MILES_ICLOUD_APP_PASSWORD=xxxx-xxxx-xxxx-xxxx
   ```
3. MILES connects via CalDAV at `https://caldav.icloud.com`.
4. MILES reads `.env` only when it starts, so restart MILES after adding or changing these lines. Use the names exactly as shown: MILES ignores a key it doesn't know, without a warning.

If either set of credentials is missing, MILES disables that provider with a clear message and keeps running.
