# Testing a mock deal on two phones

This covers build step 7's definition of done: two people on two phones complete a mock deal, and each screen updates within a few seconds of the other.

Passkeys only work over HTTPS (or on `localhost`), so phones on plain `http://192.168.x.x` can't use them. A Cloudflare quick tunnel gives the dev stack a temporary public HTTPS address. Because Next.js proxies the API (CLAUDE.md D15), the tunnel only needs to point at the frontend.

## Before you start

- **The tunnel URL is public while it runs.** Anyone who has it can reach your dev stack, including Django admin and a `DEBUG=True` backend. It's a long random URL, but only run the tunnel while you're testing, and stop it (Ctrl+C) when you're done.
- **Passkeys belong to one domain.** A passkey made on `https://abc.trycloudflare.com` works only there. A quick tunnel gets a new random URL every time it starts, so passkeys from a previous run stop working. Authenticator app codes keep working across runs, so set one up on each test account as a backup (Security in the app's header).
- Mocks are on: no real ID is checked and no real money moves. The yellow banner says so.

## 1. Install cloudflared (once)

In PowerShell:

```powershell
winget install --id Cloudflare.cloudflared
```

Close and reopen the terminal so `cloudflared` is on the PATH. No Cloudflare account is needed for a quick tunnel.

## 2. Start the tunnel

With the stack already running (`make up`, or `docker compose up -d`):

```powershell
cloudflared tunnel --url http://localhost:3000
```

It prints a line like `https://random-words-here.trycloudflare.com`. Leave it running.

## 3. Point the app at the tunnel

Edit `.env` in the repo root. Use the hostname from step 2, and keep the `https://` only on the first line:

```dotenv
FRONTEND_ORIGIN=https://random-words-here.trycloudflare.com
WEBAUTHN_RP_ID=random-words-here.trycloudflare.com
DEV_ALLOWED_ORIGINS=random-words-here.trycloudflare.com
```

Then recreate the containers so they read the new values. A plain `restart` keeps the old environment:

```powershell
docker compose up -d --force-recreate backend celery_worker celery_beat frontend
```

What each value does:

- `FRONTEND_ORIGIN`: the only origin Django trusts for CSRF, the origin passkeys are checked against, and the base of invite links.
- `WEBAUTHN_RP_ID`: the domain passkeys are created for.
- `DEV_ALLOWED_ORIGINS`: lets the Next.js dev server serve its assets to that hostname.

## 4. Run the deal

1. **Phone A (seller):** open the tunnel URL and tap Get started. Create an account and a passkey, then Start a deal (you're the seller, enter the VIN and a price). Create the invite link and send it to phone B.
2. **Phone B (buyer):** open the link, then create an account and a passkey. It lands on the deal.
3. Both phones: Verify your identity (simulated).
4. One phone proposes terms, and both accept.
5. **Buyer:** Fund escrow. Confirm with Face ID or a fingerprint when asked.
6. **Seller:** record the mileage. Both phones: open and sign each document.
7. Both phones: Confirm the handoff.
8. **Buyer:** Release the funds. The deal closes by itself a moment later.
9. **Buyer:** Title and register the car, the checklist.

During steps 5 to 8, keep both screens open and check that each one catches up with the other within about 3 seconds.

Also check:

- **Install prompt.** After creating or joining the deal, the overview offers to add RightCar to the home screen. Try the installed version too: it opens full screen, and the bottom buttons clear the home indicator.
- **Offline page.** Turn on airplane mode and reload a screen. It shows the offline page, not a browser error.

## 5. Put things back

1. Stop the tunnel with Ctrl+C.
2. Set `.env` back to the defaults:

   ```dotenv
   FRONTEND_ORIGIN=http://localhost:3000
   WEBAUTHN_RP_ID=localhost
   DEV_ALLOWED_ORIGINS=
   ```

3. Run the same `docker compose up -d --force-recreate ...` command as in step 3.

## If something goes wrong

| Symptom | Likely cause |
|---|---|
| 403 "CSRF verification failed" on every button | `FRONTEND_ORIGIN` doesn't exactly match the tunnel URL (check the `https://` and that there's no trailing slash), or the containers weren't recreated |
| "We couldn't verify that passkey" | `WEBAUTHN_RP_ID` doesn't match the tunnel hostname, or the passkey was made on an earlier tunnel URL |
| The page loads but never becomes interactive | `DEV_ALLOWED_ORIGINS` is missing the tunnel hostname |
| A step never finishes ("Escrow is confirming…" forever) | The Celery worker is running old code. `docker compose restart celery_worker` |
| A code change doesn't show up | Docker on Windows doesn't pass file changes into the container. `docker compose restart frontend` |
