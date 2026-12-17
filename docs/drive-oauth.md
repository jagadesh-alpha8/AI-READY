# Google Drive imports

The OAuth client is optional. Public link imports can still use GOOGLE_DRIVE_API_KEY.
A connected user can read private folders and share their contents with the assessment team.

## Configuration

1. Enable the Drive API and register a Google web OAuth client. Allow the drive.readonly scope and add the account as a test user if applicable. This restricted scope covers all readable Drive files.
2. Set GOOGLE_DRIVE_CLIENT_ID, GOOGLE_DRIVE_CLIENT_SECRET and GOOGLE_DRIVE_REDIRECT_URI in backend/.env for local development or the root .env on the Compose host. Keep secrets outside Git.
3. Register the exact callback URL at /api/v1/drive/oauth/callback/ on the origin serving the API. Use HTTPS in production. A local server needs its own registered localhost redirect and a matching local setting.
4. Apply the documents migration and reload both the web backend and the Celery worker with the same settings. Check /api/v1/health before signing in.
5. On Documents, choose Connect Google Drive. Approve access and return to the original tab. Connecting does not start a job. The original uploader can choose Resume on a stopped or failed import.

## Operation

The worker rescans the saved folder and skips previously recorded Drive IDs and final validation decisions. New files in the folder can be included. Temporary blocks trigger retries with increasing delays. Stop cancels the job between files. A later Resume creates a new task ID.

Disconnect removes the local encrypted refresh token. To revoke the Google grant, remove the application from your Google account connections as well. Rotating the Django secret or OAuth client secret requires reconnecting. OAuth does not remove Google's traffic or quota limits.
