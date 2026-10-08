# Deploying the public demo (Render + Cloudflare R2)

Build step 10, CLAUDE.md D20. Everything Render runs is described in `render.yaml` at the repo root. The demo runs on mocks, so no real money, ID, or title check is involved, and every screen shows the demo banner.

What it costs: the database, Redis, and both web services are on free plans. The **Celery worker has no free plan** (Render's smallest, `starter`, also called `0.5c-512mb`). Check its price on [render.com/pricing](https://render.com/pricing) before you apply the Blueprint. R2's free tier covers a demo many times over.

## 1. Cloudflare R2 (documents)

Bills of sale and odometer disclosures are encrypted by the app before upload, so the bucket only ever holds ciphertext (D14). It must still be private.

1. In the Cloudflare dashboard, open **R2 Object Storage** and create a bucket, for example `rightcar-documents`. Location hint: Eastern North America. Leave **public access off**, and don't connect a custom domain.
2. Under **R2 > Manage API tokens**, create a token with **Object Read & Write**, limited to that one bucket.
3. Write down three values. The secret is only shown once.
   - **Access Key ID**
   - **Secret Access Key**
   - The **S3 endpoint**: `https://<your account id>.r2.cloudflarestorage.com` (no bucket name on the end)

## 2. Render

1. Push `main` to GitHub, so Render can see `render.yaml`.
2. In the Render dashboard: **New > Blueprint**, connect the GitHub repo, and pick `main`.
3. Render lists the five things it will create (`rightcar`, `rightcar-api`, `rightcar-worker`, `rightcar-redis`, `rightcar-db`) and asks for the values marked `sync: false`. The addresses aren't known yet, so enter the ones Render will most likely give (step 4 checks them):

   | Variable | Service(s) | Value |
   |---|---|---|
   | `FRONTEND_ORIGIN` | rightcar-api, rightcar-worker | `https://rightcar.onrender.com` |
   | `WEBAUTHN_RP_ID` | rightcar-api | `rightcar.onrender.com` |
   | `ALLOWED_HOSTS` | rightcar-api | `rightcar.onrender.com` |
   | `BACKEND_INTERNAL_URL` | rightcar | `https://rightcar-api.onrender.com` |
   | `STORAGE_BUCKET` | rightcar-api, rightcar-worker | the bucket name |
   | `STORAGE_ENDPOINT` | rightcar-api, rightcar-worker | the S3 endpoint |
   | `STORAGE_ACCESS_KEY` | rightcar-api, rightcar-worker | the Access Key ID |
   | `STORAGE_SECRET_KEY` | rightcar-api, rightcar-worker | the Secret Access Key |
   | `SENTRY_DSN` | rightcar-api, rightcar-worker | blank, or a Sentry DSN |

   Render generates `DJANGO_SECRET_KEY`, `FIELD_ENCRYPTION_KEY`, and `MOCK_WEBHOOK_SECRET` itself. **Never regenerate `FIELD_ENCRYPTION_KEY`**: every stored document and encrypted name would become unreadable.
4. Apply. When everything is live, open each web service and check its real address at the top of its page. If a name was taken, Render adds a suffix (for example `rightcar-x7k2.onrender.com`). If either address differs from step 3:
   - Fix the four address variables in each service's **Environment** tab. Passkeys are bound to the exact hostname, so `WEBAUTHN_RP_ID` must match the frontend's.
   - Redeploy `rightcar-api` and `rightcar-worker`.
   - Redeploy `rightcar` with **Manual Deploy > Deploy latest commit**. A restart isn't enough: `BACKEND_INTERNAL_URL` is baked in when the frontend builds.
5. Create your admin account. Free web services have no shell, but the worker does: open **rightcar-worker > Shell** and run `python manage.py createsuperuser`. Use a different email from your customer account, the same as in dev.

The database migrations and the Maryland rules load on their own every time `rightcar-api` starts (`backend/bin/start-web.sh`).

## 3. Check it works

- `https://rightcar-api.onrender.com/healthz/` shows `{"status": "ok"}`.
- `https://rightcar-api.onrender.com/admin/` shows the styled Django admin sign-in. The ops queue lives here.
- `https://rightcar.onrender.com` shows the app with the demo banner. Register, set up a passkey, and start a deal.
- The **definition of done**: a full mock deal from start to closed, on two phones, against the public address. Per the owner's rule, it passes twice, on separate days, before step 10 is checked off.

## Things to know

- **The first visit after a quiet spell is slow.** Free web services sleep after 15 minutes without traffic, and waking takes about a minute. Both the app and the API sleep, so open the app a minute before showing it to someone.
- **The free database expires 30 days after it's created.** Render then gives 14 days to upgrade it to a paid plan before deleting it. For a longer-lived demo, upgrade it, or recreate it and start over with empty data.
- **Free Redis loses its data when it restarts.** Celery only uses it to pass messages, and the outbox resends anything that was waiting (CLAUDE.md section 5.3), so nothing is lost.
- **Run exactly one worker instance.** Beat runs inside the worker (`backend/bin/start-worker.sh`). Two instances would send every scheduled job twice. The jobs lock their rows, so nothing would happen twice, but it's wasted work. Split beat into its own worker before scaling.
- **Deploys happen on every push to `main`.** All three app services rebuild.
