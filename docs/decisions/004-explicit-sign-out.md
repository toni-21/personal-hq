# 004 Explicit sign-out only

The owner asked not to be signed out by inactivity or by background activity checks. The previous rolling 90-day session and the browser activity heartbeat caused a 401 on the activity route to clear the UI immediately after login and on screen changes.

Sessions now last until explicit logout or password reset. The client no longer sends an activity heartbeat. The browser still checks state on focus and on a timer so setup and revocation are reflected, but a failed background activity call can never end the session. The server keeps a long expiry as a safety cap.

Consequences: a leaked session cookie remains valid until logout or password reset, so the laptop trust boundary matters more. Revoke with Settings or `make reset-password`. Clearing browser data removes the cookie. The `activity` endpoint remains for compatibility but is no longer used by the app.
