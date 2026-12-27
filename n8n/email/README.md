# Email workflows (n8n + Gmail)

Two small workflows that reach the store owner by email, even when the dashboard is closed.

| File | When | What |
|---|---|---|
| `email_escalation_alert.json` | every 2 minutes | One email per new case in `mp.escalations` (discount, complaint, low confidence…): the customer's message, why it was handed over, the channel, the time, and a button to the dashboard. Test-channel cases get `[تجربة]` in the subject. |
| `email_weekly_report.json` | every Saturday 9:00 | Last 7 days from `mp.agent_logs`: customer messages (next to the week before, no % or arrows), answered by the system alone (a reply, a clarifying question, or a greeting, without going to the owner), handed to the owner, open cases, owner requests, average reply time, top 5 topics. |

Nothing in the Main Agent changes. The alert workflow adds one column, `mp.escalations.emailed_at`, so each case is emailed once
(`ALTER TABLE … ADD COLUMN IF NOT EXISTS`, safe to run again; also in `database/main_agent/init.sql` for new installs).

## Setup (once)

1. **Gmail App Password**: Google account → Security → 2-Step Verification (must be on) → App passwords → name `MarketPilot n8n` → copy the 16 letters.
2. **n8n credential**: Credentials → Add → **SMTP** → name it exactly `Gmail SMTP`
   Host `smtp.gmail.com` · Port `465` · SSL/TLS ON · User = the Gmail · Password = the App Password.
   The password lives only in n8n credentials: never in a file, chat or Git.
3. **Import** both files: Workflows → ⋯ → Import from file.
4. In each workflow open **Settings** and change `owner_email`, `from_email` (the same Gmail), `dashboard_url`.
   Weekly report: `include_test` = true while trying it with test messages, false for the real store.
5. Open the **Postgres** nodes and pick the existing `marketpilot_db` credential if n8n asks; open **Send email** and pick `Gmail SMTP`.
6. Try: send «بدي خصم» from the dashboard (customer test mode) → in the alert workflow press **Execute workflow** → the email arrives.
   For the report press **Execute workflow** in it.
7. Turn both workflows **Active**.
