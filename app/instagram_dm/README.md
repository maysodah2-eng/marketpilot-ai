# Instagram DM relay

Replies to Instagram direct messages with the Main Agent: Instagram -> `relay.py` -> n8n Main Agent -> reply on Instagram.

Only this relay is opened to the internet (Cloudflare tunnel). n8n stays on `localhost`, and the relay accepts only webhooks signed by Meta (`X-Hub-Signature-256`). Logs never contain message texts.

## Pilot limits
- The Meta app is not reviewed by Meta, so it only works for accounts that have a role on the app (testers). Real customers of the shop do not get replies.
- Tested on the test account `market.pilotai`, not on the shop's account.
- `IG_DM_ENABLED=0` stops all replies at once; `IG_DM_ALLOWED_SENDERS` limits replies to chosen people.
- History is kept in memory for the last 10 turns per person and is lost when the relay restarts.

## Run
1. Fill the `IG_DM_*`, `IG_APP_SECRET` and `INSTAGRAM_DM_TOKEN` lines in `.env` (see `.env.example`).
2. `python app/instagram_dm/relay.py`
3. In a second window: `cloudflared tunnel --url http://localhost:8600`
4. Meta app -> Webhooks (Instagram): callback URL `<tunnel URL>/instagram/webhook`, verify token = `IG_DM_VERIFY_TOKEN`, subscribe to `messages`.
