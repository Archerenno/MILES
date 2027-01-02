# Calendar credentials (ML-07)

**Status:** iCloud works. Google sign-in isn't built yet (#170), so Google shows as needing a sign-in once its client file is in place. Set these up to use MILES with real calendar data.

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
5. Signing in to Google isn't built yet (T16 of ML-07). It will open a browser for consent (scope: `calendar.readonly`) and save the token to `private/secrets/google_token.json`. Until then MILES shows that Google needs a sign-in.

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
