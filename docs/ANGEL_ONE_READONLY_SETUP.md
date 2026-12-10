# Angel One SmartAPI — read-only live feed setup

This integration subscribes only to the NIFTY 50 index. It does not contain an order-placement path.

## Render environment variables

Add these as secret environment variables to the existing Render backend service. Never put their values in GitHub, APK source, screenshots, or chat.

- `ANGEL_ONE_API_KEY` — SmartAPI app API key.
- `ANGEL_ONE_CLIENT_CODE` — Angel One client code.
- `ANGEL_ONE_REDIRECT_URL` — optional; defaults to `https://nifty-ai-trader-pro.onrender.com`, which must exactly match the Redirect URL registered in SmartAPI.
- `ANGEL_ONE_NIFTY_TOKEN` — optional; defaults to `99926000` (Nifty 50 index).

No PIN, password, TOTP seed, or TOTP code is collected by this app. The Android panel requests a publisher-login URL and opens Angel One's official login page. After the user completes login there, Angel One redirects to the registered backend URL with short-lived session tokens and a state value. The backend validates the state and keeps the tokens in process memory only. Uvicorn access logging is disabled so callback query strings are not written to application access logs.

## IP restriction clarification

Angel One's SmartAPI announcement says static-IP restrictions apply to order and GTT APIs; ordinary login and market-data APIs do not require a registered static IP. This project does not call order or GTT APIs. Do not purchase a dedicated IP solely for this read-only feed.

## Verification

- `GET /api/providers/angel-one` — provider connection status and missing configuration names (never secret values).
- `GET /api/providers/angel-one/login-url` — creates a short-lived, state-protected official login URL.
- `GET /api/providers/angel-one/quote` — latest parsed NIFTY index quote, only after a real packet arrives.
- `GET /api/market` and `GET /api/market/latest?symbol=NIFTY` — normalized read-only stream cache.

A green connection state is not enough by itself: verify a recent exchange timestamp and changing LTP during an open market session. SmartAPI sessions expire daily; repeat the official login when required.

## Data limitations

NIFTY 50 is an index, not a traded instrument. Its index feed may report zero volume. Use the index price for trend context; do not treat zero index volume as market-wide traded volume. A separate, authorized futures/constituent subscription is required for traded-volume analysis. Options PCR and OI require options-chain data and are not inferred from the index tick.
