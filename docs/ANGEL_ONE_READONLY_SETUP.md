# Angel One SmartAPI — read-only live feed setup

This integration subscribes to the NIFTY 50 index only. It does not contain an order-placement path.

## Render environment variables

Add these as **secret environment variables** to the existing Render backend service. Never put their values in GitHub, APK source, screenshots, or chat.

- `ANGEL_ONE_API_KEY` — SmartAPI app API key.
- `ANGEL_ONE_CLIENT_CODE` — Angel One client code.
- `ANGEL_ONE_PIN` — trading PIN used only for SmartAPI authentication.
- `ANGEL_ONE_TOTP_SECRET` — Base32 TOTP setup secret from the authenticator enrollment screen (not a one-time TOTP code).
- `ANGEL_ONE_CLIENT_PUBLIC_IP` — the backend's stable outbound public IP that has been allowlisted in SmartAPI.
- `ANGEL_ONE_CLIENT_LOCAL_IP` — optional; defaults to 127.0.0.1.
- `ANGEL_ONE_MAC_ADDRESS` — optional; defaults to 00:00:00:00:00:00.
- `ANGEL_ONE_NIFTY_TOKEN` — optional; defaults to 99926000 (Nifty 50 index).

The backend generates a fresh TOTP for login in memory. JWT/feed tokens are held in process memory only and are never returned by API endpoints or written to logs.

## Important network prerequisite

The SmartAPI app configuration in the Angel One portal has primary/secondary IP fields. The backend's actual outbound public IP must be stable and must match an IP allowed in that portal. A generic Render service may not have a dedicated static outbound IP; verify this in Render before entering an IP. If the outbound address can change, use a hosting plan/provider with static egress or the connection may be rejected.

## Verification

- `GET /api/providers/angel-one` — provider connection status and missing configuration names (never secret values).
- `GET /api/providers/angel-one/quote` — latest parsed NIFTY index quote, only after a real packet arrives.
- `GET /api/market` and `GET /api/market/latest?symbol=NIFTY` — normalized read-only stream cache.

A green connection state is not enough by itself: verify a recent exchange timestamp and changing LTP during an open market session.

## Data limitations

NIFTY 50 is an index, not a traded instrument. Its index feed may report zero volume. Use the index price for trend context; do not treat zero index volume as market-wide traded volume. A separate, authorized futures/constituent subscription is required for traded-volume analysis. Options PCR and OI require options-chain data and are not inferred from the index tick.
