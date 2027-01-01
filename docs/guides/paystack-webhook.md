# Setting the Paystack webhook

Paystack calls the backend when money moves. Without this, renewals, failed monthly charges and cancellations never reach the site.

| | |
|---|---|
| URL | `https://api.thetowncrier.fyi/api/payments/paystack/webhook/` (keep the final slash) |
| Events used | `charge.success`, `subscription.create`, `invoice.payment_failed`, `subscription.not_renew`, `subscription.disable` |
| Secret | none of its own: Paystack signs each call with your secret key, and the backend checks it |

Paystack sends every event to the one URL; there is nothing to select.

## Live mode (needs an activated Paystack business)

1. Render, service `towncrier-api`, **Environment**: set `PAYSTACK_LIVE_SECRET_KEY` (`sk_live_…`) and save. The service restarts.
2. Vercel, Production variables: set `VITE_PAYSTACK_PUBLIC_KEY` (`pk_live_…`) and redeploy.
3. Paystack dashboard, **Settings → API Keys & Webhooks**, in live mode: paste the URL above into **Live Webhook URL** and save.

Never paste a secret key into a chat, issue or commit.

## Test mode

The test and live webhook URLs are separate fields. Leave **Test Webhook URL** pointing at Staging or a local tunnel, never at production: production checks signatures with the live key, so test events are refused.

## Check it

1. This must answer `401` (reachable, and unsigned calls refused):

   ```powershell
   curl.exe -s -o NUL -w "%{http_code}" -X POST https://api.thetowncrier.fyi/api/payments/paystack/webhook/
   ```

2. Make one small real donation on the live site. It should show as paid in the admin dashboard.
3. If it does not, look at the Render logs for `/api/payments/paystack/webhook/`: `401` means the live key on Render does not match the account that sent the event; `500` means the handler failed, and the log has the error.

Moving the backend to another host needs no change here, as long as `api.thetowncrier.fyi` points at it.
