# CLAUDE.md: RightCar

This file is the single source of truth for the RightCar codebase. Claude Code reads it automatically at the start of every session, and every human developer should read it before touching anything.

It explains four things:

1. **What RightCar is** and what v1 does (and does not) do
2. **Why every major decision was made**, including decisions that were changed along the way
3. **How the system works**: the deal state machine, money handling, security, and AI rules
4. **Where everything lives**: a full repo map plus a "where do I go to change X" table

If you change an architectural decision, update this file in the same pull request. An outdated CLAUDE.md is worse than none.

---

## Table of contents

1. Project overview
2. v1 scope
3. Decision log (what we chose, what we changed, and why)
4. Tech stack and reasoning
5. Core architecture patterns
6. The deal state machine
7. Money rules
8. Security rules
9. AI assistant rules
10. Maryland rules engine
11. Frontend and PWA rules
12. Repo map
13. "Where do I go to..." quick reference
14. Environment variables
15. Commands
16. Build order and definition of done
17. Working rules for Claude Code and developers
18. Open items and things to verify
19. Glossary
20. Build log and change tracking

---

## 1. Project overview

**RightCar** is a Maryland-first platform that makes private party car sales (person to person) safe, transparent, and simple.

Buyers and sellers who already found each other anywhere (Facebook Marketplace, Craigslist, word of mouth) bring their deal into RightCar. RightCar verifies both people, checks the vehicle's title history, generates and collects signatures on the required documents, holds the buyer's money through a licensed escrow partner until the handoff, releases funds to the seller, and then walks the buyer step by step through titling and registering the car in Maryland.

**Long-term vision (not v1):** an AI-powered marketplace for dealer and private party cars, new and used, that handles the entire process from finding a car to getting it in the driveway, with dealers paying a flat monthly subscription.

**Guiding principles (these apply to every feature):**

- **The customer is in control.** Nothing is submitted, signed, funded, or released without the customer's explicit action.
- **Every number is explained.** Any price, fee, or amount can be traced back to where it came from.
- **Every document is explained** in plain language before signing.
- **The AI shows its work** and cites its sources.
- **No surprises.** The fee is shown up front. Agreed terms must match the documents.
- **Educate, don't steer.** We lay out options. The customer decides.

---

## 2. v1 scope

### v1 includes

- Maryland only
- Private party sales only
- Sellers who have the title in hand with **no liens**
- Buyers paying cash or using outside pre-approved financing (the buyer's lender pays into escrow like any other funding source)
- Identity verification for both parties
- VIN decode (NHTSA vPIC) and title history check (NMVTIS-approved provider)
- Offers and final terms agreed in writing inside the app
- Licensed escrow partner holds the buyer's funds
- E-signed bill of sale and odometer disclosure at handoff
- Handoff confirmation by both parties
- Funds released to the seller, with fees deducted automatically
- A TurboTax-style guided Maryland titling and registration checklist for the buyer
- An AI assistant that explains the process, documents, and fees using our own data only
- Internal ops tools for stuck, flagged, and disputed deals

### v1 explicitly does NOT include

- Cars with liens or loan payoffs (v2)
- Financing offered through RightCar (v2)
- Filing title or registration at the MVA on the buyer's behalf (v2, pending legal answer)
- Pre-purchase inspection scheduling (v2)
- Dealer listings, dealer subscriptions, or the marketplace (later, browse without an account, see D17)
- Leases (later)
- States other than Maryland (later, one at a time)
- Native iOS or Android apps (later, if ever)

### Business model

- **Fee:** $99 from the buyer and $99 from the seller, collected only when the deal completes (at escrow release)
- **No fee** if the deal is cancelled or expires
- Fee amounts live in configuration, never hardcoded in business logic
- **RightCar never owns the car and never holds the money.** This is a legal requirement of our model, not a preference.

---

## 3. Decision log

This section records every major decision, including the ones we changed. Read it before proposing a change, because most "why don't we just..." questions are answered here.

### D1. Business model: pure facilitator (changed twice)

- **Original idea:** a full B2B2C dealership platform where dealers pay a subscription, the AI handles the whole deal, and the app integrates directly with dealer finance systems like RouteOne and Dealertrack.
- **Why it changed:** those systems (and credit bureaus) do not grant API access to a solo developer. Dealers will not pay a subscription before there are buyers, and buyers will not come before there is inventory (the two-sided cold start problem).
- **Second idea:** become a licensed Maryland dealer and act as a pass-through, legally buying each private party car and reselling it to the buyer (the model KeySavvy uses, under a Minnesota dealer license).
- **Why it changed:** the moment RightCar owns a car, even briefly, it becomes the dealer of record. That brings the FTC Used Car Rule, possible Maryland implied warranty obligations on newer used cars, state inspection requirements before resale, garage liability insurance, capital for inventory, and dealer audits. That is far too much liability and physical operations for a solo launch.
- **Final decision:** pure facilitator. The buyer and seller remain the legal parties to the sale. A licensed escrow partner holds the money. RightCar provides verification, documents, workflow, guidance, and support. This is closer to the PrivateAuto model (which uses a partner bank, USALLIANCE Financial, and never handles funds itself).
- **Tradeoff we accept:** without a dealer license we cannot do lien payoffs as easily, issue temporary tags, or unlock lenders that only fund dealer sales. That is why v1 excludes liens and RightCar-arranged financing.

### D2. Fee model: flat and split (changed)

- **Original idea:** 3% of the sale price, paid by the seller.
- **Why it changed:** 3% of a $25,000 car is $750, which private sellers will not pay (avoiding fees is why they sell privately). The market benchmark is about $200 per deal (KeySavvy charges $99 per side).
- **Final decision:** $99 buyer plus $99 seller, collected at release.
- **Open issue:** the escrow partner's own fee (Escrow.com, for example, charges roughly 0.89% to 3.25% on vehicles) may be larger than ours. Whether that is absorbed or passed through is undecided and determines whether each deal is profitable. See section 18.

### D3. Payments: licensed escrow partner, not a bank integration

- **Why:** holding customer money ourselves can trigger money transmitter licensing in nearly every state. A PrivateAuto-style direct bank integration needs a bank partnership, which is a heavy lift for a solo founder. A licensed escrow partner with an API is the fastest legal path, and holding funds until handoff protects the buyer.
- **Known problem:** Escrow.com requires wire transfers for vehicle purchases over $5,000 and does not accept buyer ACH. Wires are slow, cost the buyer a bank fee, and do not process on weekends. The escrow partner is therefore not chosen yet, and the code talks to escrow only through an adapter (see D10).

### D4. v1 scope: no liens

- **Why:** a lien payoff means requesting a payoff quote, sending money to a lender, and waiting days or weeks for a paper title to arrive. That turns a clean workflow into a long, fragile one with third-party dependencies. Excluding liens keeps the state machine simple and the failure modes manageable.

### D5. MVA filing: guided checklist in v1, filing in v2

- **Why:** filing title paperwork on someone else's behalf may require a Maryland Title Service Agent license (or a dealer license). We do not know yet. A guided, interview-style checklist gives the buyer high value with no licensing risk, and the question only affects v2.

### D6. Backend framework: Django + DRF instead of FastAPI

- **Why:** this is a workflow system that needs internal operations tooling from day one (reviewing flagged titles, fixing stuck deals, handling disputes). Django Admin provides that almost for free. Django's ORM, transactions, migrations, and auth are mature and well understood. FastAPI is excellent for pure API services, but we would have to build all the admin tooling ourselves.

### D7. Real-time updates: polling in v1 (changed from SSE)

- **Original idea:** Server-Sent Events (SSE) so the other party's screen updates instantly during the handoff.
- **Why it changed:** Django under Gunicorn runs on synchronous WSGI workers. Each long-lived SSE connection would tie up a worker, and a lot of users holding connections open would exhaust the server.
- **Final decision:** state-aware polling with TanStack Query (fast during active handoff states, slower otherwise, off for finished deals). A 3 second delay is fine for the handoff.
- **Future upgrade path:** SSE with gevent Gunicorn workers if polling load becomes a problem. Django Channels (ASGI) is overkill for status updates.

### D8. MFA: passkeys first (changed from SMS)

- **Original idea:** SMS or authenticator codes before funding or releasing money.
- **Why it changed:** asking a nervous buyer to go find a text message in a parking lot is bad UX, and SMS can be SIM-swapped.
- **Final decision:** passkeys (WebAuthn) as primary, using Face ID or fingerprint. TOTP authenticator apps as the fallback. SMS only as a last resort, with a clear note that it is the least secure option.

### D9. Mobile: Progressive Web App instead of native apps

- **Why:** native iOS and Android apps would triple the codebases, add app store review cycles, and create version fragmentation. A PWA is one codebase, installs to the home screen, runs full screen, can use the camera, and ships updates instantly.
- **Known limits:** iOS PWAs have weaker background features. Nothing critical in v1 happens in the background, so this is acceptable.

### D10. Every outside service behind an adapter

- **Why:** we cannot get real partner credentials during the portfolio build, and we do not want real money moving while building. Each partner (identity, title history, escrow, e-signature, SMS, email) has one interface with a mock implementation and a real implementation. Switching is a settings change, not a code change. It also means switching providers later only requires writing one new adapter class.

### D11. AI never reads contracts and never invents numbers

- **Why:** having a language model interpret legally binding documents is a liability risk, and models can state fees, laws, or ratings incorrectly with confidence. The AI only explains structured data that our own code produced (the rules engine, deal records, document fields). See section 9.

### D12. Bill of sale and odometer signed at handoff, after funding (changed)

- **Original order:** documents signed, then funding.
- **Why it changed:** the odometer disclosure must reflect the mileage at the moment ownership transfers, and the date of sale should be the handoff date. Funding first also protects the seller: nobody signs over a car until the money is confirmed in escrow.
- **Final order:** terms agreed, buyer funds escrow, both parties meet, record odometer, sign documents, confirm handoff, release funds.
- **Verify with the attorney** that this order works for Maryland (see section 18).

### D13. Brand language: no "guarantees"

- **Why:** title checks reduce risk but do not eliminate it. Promising a "guarantee" can create legal and insurance obligations. Use "verified title history" and "identity-verified seller" unless and until we back a guarantee with real money.

### D14. Documents: encrypted in the app, viewed through RightCar-signed links (changed)

- **Original idea:** store documents in object storage with the provider's at-rest encryption, and hand out the provider's own presigned URLs that expire in 15 minutes.
- **Why it changed:** section 8 also requires application-level encryption for the names on these documents. Once a PDF is encrypted by RightCar before upload, a provider's presigned URL would only hand the viewer ciphertext. Relying on provider encryption alone also means one misconfigured (public) bucket exposes every bill of sale in plain text.
- **Final decision:** every PDF is encrypted with `apps/core/encryption.py` (Fernet) before it is written, so storage only ever holds ciphertext. Links are minted by `apps/documents/storage.py::create_view_url()`: a Django-signed token naming the document, the variant (unsigned or signed), and the user it was issued to, valid for 15 minutes, generated per request after a permission check. `apps/documents/views.py` serves it only to that same logged-in user, re-checks their access to the deal, decrypts, and re-verifies the SHA-256 before serving. That is everything a presigned URL gives, plus two things it can't: a forwarded link is useless to anyone else, and revoked access takes effect immediately rather than when the link expires.
- **Tradeoff we accept:** PDF bytes pass through Django instead of streaming straight from the bucket. Handoff documents are about 25 KB, so this is negligible on sync workers (D7).
- **Side effect:** because storage only holds ciphertext, dev keeps documents on local disk (`backend/media/documents/`, gitignored) and needs no real R2 credentials to run a full mock deal. Only `prod.py` points the `documents` storage alias at S3-compatible storage.

### D15. The browser talks to one origin: Next.js proxies the API

- **Why:** passkeys are bound to one domain, and a session cookie is simplest and safest when the browser never makes a cross-site request. Serving the frontend on `:3000` and calling Django on `:8000` directly works on a desktop, but breaks the moment the app is reached through an HTTPS tunnel or a real domain.
- **Decision:** Next.js rewrites `/api/*` and `/documents/*` to Django (`BACKEND_INTERNAL_URL`). The browser only ever sees `FRONTEND_ORIGIN`, which is also the passkey origin and the only CSRF-trusted origin. Django reads the real host from `X-Forwarded-Host`.
- **Tradeoff we accept:** every API call takes one extra local hop through the Next.js server. At portfolio scale that's negligible.

### D16. Accounts: our own User model, passwordless customers

- **Why:** passkeys are primary (D8), so a password would only be a weaker second way in. Django's built-in User also assumes a username, and swapping the user model later is one of Django's hardest migrations.
- **Decision:** `apps.accounts.User` signs in by email and has a UUID primary key and an encrypted `full_name`. Customers have no usable password: they sign in with a passkey, or with email plus an authenticator app code. Only staff accounts made by `createsuperuser` get a password, for Django admin. v1 has no separate `Role` model: ops staff are `is_staff` accounts, and finer ops permissions use Django's own groups once the ops tools exist (build step 9).
- **Step-up** (section 8) is a session record per deal, valid 5 minutes, satisfied by a passkey or an authenticator code (`apps/accounts/step_up.py`).
- **Deferred** (section 18): SMS as a last resort, email ownership checks, and account recovery.

### D17. Browsing never needs an account. Creating one always needs a passkey.

- **Decision (owner):** anyone can browse cars without an account, the way CarGurus and Autotrader work for both private party and dealer listings. An account is optional at any time (to save searches or favorites, say), and creating one always includes setting up a way to sign in: a passkey, or an authenticator app for devices that can't make one (D8, the owner confirmed keeping this fallback). D16 already works this way. An account, and the identity check that comes with a deal, become required only once someone has found a car and wants to move forward on it.
- **What it means today:** v1 has no listings to browse (D1, section 2). The one place it applies is the invite link: anyone who opens it sees the car's VIN, the asking price, who sent it, and which side they'd be on, before being asked to create an account (`GET /api/invites/preview/`). Once someone has joined, the same link shows nobody else anything about the deal.
- **What it means later:** the marketplace must be built browse-first. Search, results, and listing pages are fully public and never behind sign-in. The account and passkey prompt appears at the moment of commitment (starting a deal or making an offer), and it comes back to the listing the person was on afterwards.
- **Planned: saved invites (owner request, not built yet).** For someone with an account, every invite they open is saved to an "Invites" list, so a buyer interested in several cars can come back to each one and go straight to that vehicle. A saved invite is removed when the person deletes it, or when the vehicle is no longer available. In v1 terms that means the deal was cancelled or expired, or someone else joined with the link. With the marketplace, it also means the listing was taken down. Details to settle when it's built:
  - Saving an invite must not join the deal. Joining stays an explicit tap (the invite preview already works this way).
  - Invite links expire after 7 days (`apps/deals/invites.py`). A saved invite should outlive the token, so the list stores the deal and party it points to, not the link.
  - The list should show only what the preview shows, and re-check the deal's state each time it's opened.

### D18. Ops can refund the buyer, never pay the seller (changed: the inspection window)

- **Original decision:** the ops tools (build step 9, `apps/ops/`) can hold a deal (open a dispute), ask escrow to return the buyer's money (refund), cancel or expire an unfunded deal, and add notes. There is no ops action that releases money to the seller. Release always took the buyer's own tap with step-up auth, because "the customer is in control" (section 1) and a release can't be undone.
- **Why it changed (owner, 2026-10-08):** after the handoff the buyer has the car, the keys, and the signed title, and the money sits in escrow. A buyer who simply never released, and never returned the car, left the seller with neither, with no end date. No dispute process would ever start, because nobody opened a dispute.
- **Final decision: a 48-hour inspection window, then automatic release.** This is how escrow companies handle it (Escrow.com's inspection period works the same way).
  - When both confirm the handoff, the window starts (`Deal.release_due_at`). Its length is locked into each `DealTerms` version when it's proposed (`inspection_window_hours`, from the `INSPECTION_WINDOW_HOURS` setting), and the terms, fund, and release screens say so up front, so it's never a surprise.
  - During the window the buyer can release early (their tap, step-up), or report a problem. After the handoff only the buyer can report one, and only one of three reasons counts, because a private sale is as-is: a title problem, a VIN that doesn't match, or mileage that doesn't match the odometer disclosure (`HANDOFF_PROBLEM_REASONS` in `apps/deals/services.py`).
  - If the buyer does neither, `release_due_deals` (`apps/deals/tasks.py`, Celery beat every 5 minutes) asks escrow to release. Silence is acceptance. The deal records `auto_release_requested_at`, and `guard_funds_released` accepts either that or the buyer's approval.
  - Once escrow has been asked to release, by either route, nobody can dispute the deal any more.
- **How a problem after the handoff ends:** the buyer releases after all, or the buyer returns the car, keys, and title and **the seller confirms the return in the app** (step-up, `confirm_return`), which asks escrow to refund the buyer. The buyer never gets the money back while keeping the car: `guard_refunded` refuses a refund after the handoff until the seller confirmed the return, and ops's refund button refuses too. A problem raised before the handoff still ends only in an ops refund, because the car never changed hands. The state graph has no way back from `disputed` to `funded`, so a pair who still want the sale start a new deal.
- **What still holds:** ops can never release money to the seller and never decides who gets paid. The rules both people agreed to in the terms do.
- **Every ops action needs a note**, which lands on the deal's event log with the ops person as the actor, plus Django's admin history. Each action has its own permission, granted by the "Ops" group (D16).
- **Open (section 18):** whether an automatic release disclosed up front is fine in Maryland, how a signed title is undone when the car goes back, and the escalation path when the buyer neither releases nor returns the car.

### D19. A failed identity check: retry, then cancel

- **Decision (owner, 2026-10-08):** the identity provider answers approved, needs another try (a blurry photo, glare, a timed-out session), or declined. After "needs another try" the person can run the check again, up to 3 checks per person per deal (`IDENTITY_MAX_ATTEMPTS`). A decline, or running out of tries, cancels the deal automatically (`apps/identity/services.py`).
- **Why:** cancelling on the first failure would kill real deals over a blurry photo. Sending every failure to ops would put a person in the loop of every deal, which a solo founder can't staff. Identity checks happen before funding, so no money or fee is ever involved.
- **Privacy:** the other person only learns the deal was cancelled, never why. The API (`identity_status`) and the assistant's context show a failed check only to the person themselves.
- **Demo:** the mock check passes, unless the email has `+idretry` or `+iddecline` in it (`apps/identity/adapters/mock.py`).
- **Open (section 18):** what a person whose check was declined can do next.

### D20. Portfolio deploy: Render, R2, mock assistant, free subdomain

- **Decision (owner, 2026-10-08), for build step 10:**
  - **Host: Render**, not Railway. Docker services, managed Postgres and Redis (Key Value), and background workers for Celery.
  - **Documents: Cloudflare R2.** Render's disks are wiped on every deploy unless a paid persistent disk is attached, and R2 is what `prod.py` already expects (D14). It only ever holds ciphertext.
  - **The public demo's assistant runs on the mock** (`AI_ADAPTER=mock`). Free, and nobody on the internet can run up the Anthropic bill. The real client stays a settings change away.
  - **Domain: Render's free `onrender.com` subdomain** to start. Passkeys are bound to that exact hostname (`WEBAUTHN_RP_ID`), so moving to a custom domain later means everyone registers a new passkey. Fine for a demo.
- **Why mocks in production:** step 10's definition of done is a public demo with no real money. `is_demo_mode()` stays true while the identity, title, and escrow adapters are mocks, so the demo banner shows on every screen (section 17 rule 14).
- **How it's set up** (`render.yaml`, setup in `docs/runbooks/deploy.md`):
  - Five pieces: the frontend and the API as free web services, Celery worker and beat in **one** paid background worker (`backend/bin/start-worker.sh`, background workers have no free plan), free Key Value for Redis, and free Postgres.
  - Free web services can't receive private network traffic, so Next.js reaches Django at its public `onrender.com` address. D15 still holds for the browser: people only ever use the frontend's address. Ops uses the API's own address for `/admin/`.
  - Free web services can't run a pre-deploy command, so migrations and the Maryland rules load at web startup (`backend/bin/start-web.sh`). Both are safe to repeat.
  - Static files (the admin) are served by WhiteNoise, gathered at image build time with `BUILDING_IMAGE=1`, so no secret is ever baked into an image.
  - The mock webhooks' signing secret comes from `MOCK_WEBHOOK_SECRET`, generated by Render, because the webhook endpoints are public.
- **Tradeoffs we accept:** both web services sleep after 15 minutes idle (about a minute to wake), the free database expires after 30 days, and the worker is the one monthly cost.

---

## 4. Tech stack and reasoning

### Backend

| Piece | Choice | Why |
|---|---|---|
| Language | Python 3.12 | Owner's primary language, strong ecosystem |
| Framework | Django + Django REST Framework | Admin tooling for ops, mature ORM and transactions (D6) |
| Database | PostgreSQL 16 | ACID transactions, row locking (`SELECT FOR UPDATE`), database-level constraints |
| Background jobs | Celery + Redis | Outbox delivery, webhooks, retries with backoff, document generation, reminders |
| API schema | drf-spectacular | Generates an OpenAPI schema from the DRF code automatically |
| PDFs | WeasyPrint | HTML and CSS templates rendered to PDF, easy to preview and maintain |
| Passkeys | py_webauthn | Standard Python WebAuthn implementation |
| TOTP fallback | pyotp (or django-otp) | Authenticator app codes |
| File storage | S3-compatible (Cloudflare R2 for portfolio, AWS S3 at launch) | Holds only application-encrypted ciphertext, served through 15-minute RightCar-signed links (D14), R2 has low egress cost |
| Errors | Sentry | Error tracking in every environment except test |
| Static files | WhiteNoise | Serves the admin's CSS and JS from gunicorn in production, no separate file server (D20) |
| Server | Gunicorn (sync workers in v1) | Standard, simple, fine because we poll instead of streaming (D7) |

**WeasyPrint warning:** WeasyPrint depends on OS-level C libraries (Pango, Cairo, libffi, GDK-Pixbuf, and HarfBuzz-Subset for font subsetting). `pip install weasyprint` succeeds without them, then PDF generation fails at runtime. The backend Dockerfile must install them first, and must use a Debian-based image (`python:3.12-slim`), not Alpine. Never move PDF generation to AWS Lambda, because the dependencies exceed Lambda's size limits.

### Frontend

| Piece | Choice | Why |
|---|---|---|
| Framework | Next.js (App Router) + TypeScript (strict) | Owner knows it, server rendering, strict types protect money display |
| Styling | Tailwind CSS | Fast solo development, no separate stylesheet architecture |
| Components | shadcn/ui (Radix UI underneath) | Accessible, clean fintech look, code is copied into the repo so we own it |
| Mobile sheets | shadcn Drawer (built on Vaul) | Swipeable bottom sheets feel native on phones |
| Server state | TanStack Query | Caching, retries, and state-aware polling (D7) |
| Passkeys (browser side) | @simplewebauthn/browser | Runs the WebAuthn prompts, pairs with py_webauthn on the backend |
| Unit tests | Vitest | Fast, TypeScript native, no config beyond the `@` alias |
| API types | openapi-typescript | Generates TypeScript types from the Django OpenAPI schema |
| PWA | Web app manifest plus a small hand-written service worker (`public/sw.js`) | Installable, full screen, an offline page (D9). Serwist was considered and not needed: the Next.js guide says install prompts don't need offline caching, and a money app must never serve deal screens from a cache |

### Infrastructure

| Piece | Choice | Why |
|---|---|---|
| Local | Docker Compose | One command runs Postgres, Redis, Django, Celery, and Next.js |
| Portfolio deploy | Render (containers), free subdomain, documents on Cloudflare R2 (D20) | Simple, supports WeasyPrint dependencies, runs Celery as background workers |
| Launch deploy | AWS (ECS or similar) | Needed to meet FTC Safeguards Rule security requirements properly |
| CI | GitHub Actions | Runs ruff, mypy, pytest, frontend lint, typecheck, and tests on every push |

### Outside services (all behind adapters, D10)

| Purpose | v1 (portfolio) | Launch candidate |
|---|---|---|
| Identity verification | Mock | Persona (verify startup program terms) |
| VIN decode | NHTSA vPIC (real, free, no key) | NHTSA vPIC |
| Title history | Mock | NMVTIS-approved provider such as VinAudit |
| Escrow | Mock | Not chosen (see D3 and section 18) |
| E-signature | Built-in signing with audit trail | Dropbox Sign or DocuSign |
| SMS | Console mock | Twilio |
| Email | Console mock | A transactional email provider |
| AI | Mock or Anthropic API | Anthropic API (Claude) |

---

## 5. Core architecture patterns

These patterns exist because RightCar moves large amounts of money between strangers. A single missed webhook can mean a missing $30,000. Do not skip or work around them.

### 5.1 Explicit state machine

Every deal has exactly one state. State only changes through one function: `apps/deals/transitions.py::transition()`. That function checks that the move is allowed, checks the guard conditions, locks the deal row, writes the new state, writes an event, and writes any outbox messages, all in one database transaction. No view, task, admin action, or script may set `deal.state` directly. Full details in section 6.

### 5.2 Append-only event log

Every state change, signature, consent, and money movement writes a `DealEvent` row: what happened, who did it, when, the state before and after, and a data snapshot. Events are never updated or deleted, not even in admin. This is the audit trail, the debugging tool, the dispute evidence, and the compliance record.

### 5.3 Transactional outbox

Problem: if we update the deal and then call the escrow API, a crash between those two steps leaves the deal saying "funded" with no request ever sent.

Solution: in the same transaction as the state change, write an `OutboxMessage` row describing the external call. A Celery worker reads unsent messages, performs the call, and marks them sent. If the worker crashes, it picks the message back up on restart. External calls never happen inside a request handler or inside `transition()`.

### 5.4 Inbound webhooks are idempotent and verified

Partners sometimes send the same webhook twice. Every inbound webhook is:

1. Signature-verified (reject anything that fails)
2. Stored as an `InboundWebhook` row keyed by the provider's event ID (a unique constraint makes duplicates impossible)
3. Processed by a Celery task, which calls `transition()` if needed
4. Acknowledged with `200 OK` quickly, even for duplicates

### 5.5 Idempotency keys on money actions

Mobile connections drop in parking lots. If a buyer taps "Release funds," loses signal, and taps again, we must not process the action twice.

- The frontend generates a UUID when the user opens a money-action drawer (fund, release) and sends it as an `Idempotency-Key` header. Retries reuse the same key.
- The backend stores the key with the user, the endpoint, a hash of the request body, and the response.
- Same key, same body: return the stored response without re-running anything.
- Same key, different body: return `422` (the key was reused for a different request).
- Keys expire after 24 hours.
- Idempotency keys are a second layer. The state machine and row locks are the first layer. When the real escrow API supports idempotency keys, we pass one through as well.

### 5.6 Double-entry ledger in integer cents

Every money movement is recorded as a balanced ledger transaction. See section 7.

### 5.7 Adapters for every partner

Each partner has a base interface (`adapters/base.py`), a mock (`adapters/mock.py`), and eventually a real implementation. Settings choose which one runs. Business logic only ever imports the interface through a small factory function, never a specific provider.

### 5.8 Generated API types

`drf-spectacular` produces the OpenAPI schema from the Django code, and `openapi-typescript` turns it into `frontend/lib/api/schema.d.ts`. Run `make types` after any serializer or endpoint change. Never hand-edit the generated file, and never hand-write API response types in the frontend.

---

## 6. The deal state machine

### 6.1 States

| State | Meaning |
|---|---|
| `created` | One party started a deal with a VIN and asking price |
| `invited` | The other party has been invited |
| `parties_verified` | Both identities verified |
| `vehicle_verified` | VIN decoded, title check passed, seller confirmed title in hand and no lien |
| `terms_agreed` | Both parties accepted the same terms version (price, fees, handoff details) |
| `funded` | Escrow partner confirmed the buyer's funds are held |
| `documents_signed` | At handoff, odometer recorded, bill of sale and odometer disclosure signed by both |
| `handoff_confirmed` | Both parties confirmed the car and keys changed hands |
| `funds_released` | Buyer approved release with step-up auth (or the inspection window ended with no problem reported, D18), and escrow confirmed release |
| `closed` | Ledger balanced, fees recorded, deal complete. The buyer checklist continues separately. |

Side states:

| State | Meaning |
|---|---|
| `cancelled` | Either party cancelled before funding. No fees. |
| `expired` | A timeout passed without progress. No fees. |
| `disputed` | A problem was raised after funding and before release. Funds stay held. Ops reviews. |
| `refunded` | Escrow returned funds to the buyer. No fees. |

### 6.2 Allowed transitions

```
created           -> invited, cancelled, expired
invited           -> parties_verified, cancelled, expired
parties_verified  -> vehicle_verified, cancelled, expired
vehicle_verified  -> terms_agreed, cancelled, expired
terms_agreed      -> funded, cancelled, expired
funded            -> documents_signed, disputed, refunded
documents_signed  -> handoff_confirmed, disputed
handoff_confirmed -> funds_released, disputed
funds_released    -> closed
disputed          -> funds_released, refunded
closed            -> (terminal)
cancelled         -> (terminal)
expired           -> (terminal)
refunded          -> (terminal)
```

Note: once funds are in escrow, a deal can no longer be simply "cancelled." It must go through `refunded` so the money path is always explicit.

### 6.3 Who or what triggers each transition

| Transition | Triggered by | Key guards |
|---|---|---|
| to `invited` | Deal creator | Valid VIN, price > 0, invitee contact provided |
| to `parties_verified` | Identity webhook (via outbox and task) | Both parties have an approved verification |
| to `vehicle_verified` | Title check task plus seller confirmation | VIN decoded, title check clean, no lien, Maryland title, seller name matches verified identity |
| to `terms_agreed` | Second party accepting | Both accepted the same `DealTerms` version |
| to `funded` | Escrow webhook | Buyer initiated funding with step-up auth, amount equals agreed total |
| to `documents_signed` | Second signature | Odometer recorded, both signatures on both documents, document hashes stored |
| to `handoff_confirmed` | Second confirmation | Both parties confirmed |
| to `funds_released` | Escrow webhook | Buyer approved release with step-up auth, or the inspection window ended with no problem reported (`release_due_deals`, D18). Both parties confirmed the handoff. From `disputed`, only by the buyer's own approval |
| to `closed` | System task (`deals.close` outbox message, queued by the move to `funds_released`) | Ledger transaction balanced, fees posted |
| to `cancelled` | Either party | State is before `funded` |
| to `expired` | Scheduled task | Timeout for the current state passed |
| to `disputed` | Either party or ops | State is `funded`, `documents_signed`, or `handoff_confirmed`, and escrow hasn't been asked to release. From `handoff_confirmed`, a party report comes only from the buyer, inside the inspection window, with a reason from the list (D18) |
| to `refunded` | Escrow webhook, after an ops refund (before the handoff) or the seller confirming the car is back (after it, D18) | Refund confirmed by escrow partner. After the handoff, the seller confirmed the return |

### 6.4 Rules for changing the state machine

- The allowed transitions live in `apps/deals/states.py`. Guards live in `apps/deals/guards.py`.
- Every allowed transition needs a test that it works. Every disallowed transition needs a test that it is rejected.
- Adding a state means updating: `states.py`, `guards.py`, the frontend state labels in `frontend/lib/deal-states.ts`, the polling rules in `frontend/hooks/use-deal.ts`, the AI context in `apps/assistant/context.py` and `knowledge.py`, and section 6 of this file.

---

## 7. Money rules

1. **All amounts are integers in cents.** Use `BigIntegerField` in Django and `number` (integer) in TypeScript. $30,000.00 is `3000000`. Never use floats for money, anywhere, ever.
2. **Formatting happens only at display time**, through `frontend/lib/money.ts` and `apps/core/money.py`. Never format money in the database or in business logic.
3. **Double-entry ledger.** Every money movement is a `LedgerTransaction` containing two or more `LedgerEntry` rows whose debits and credits sum to zero. The database enforces this through the ledger service, and tests check it.
4. **Ledger accounts (v1):**
   - `escrow_held:{deal_id}`: buyer funds held by the escrow partner
   - `seller_payable:{deal_id}`: amount owed to the seller
   - `buyer_fee_receivable` and `seller_fee_receivable`
   - `platform_fee_revenue`
   - `escrow_partner_fee` (pending decision in section 18)
5. **Fee amounts come from settings** (`BUYER_FEE_CENTS`, `SELLER_FEE_CENTS`), read through `apps/payments/fees.py`. Never type `9900` anywhere else.
6. **The agreed total is locked** in the `DealTerms` version both parties accepted. Funding must match it exactly.
7. **Reconcile against the escrow partner.** A daily task (`apps/payments/reconciliation.py`) checks the ledger sums to zero, each deal's escrow balance matches its state, and every escrow request was confirmed and applied, and records anything off as a `ReconciliationIssue` for ops (`docs/runbooks/reconciliation.md`). Comparing against the partner's own records waits on a real escrow partner (section 18).

---

## 8. Security rules

- **Step-up authentication** is required before funding, before releasing funds, and before the seller confirms a returned car (which refunds the buyer, D18). Passkey first, TOTP fallback, SMS last resort. A successful step-up is valid for 5 minutes and only for that deal.
- **Never store ID images, SSNs, or full bank details.** The identity provider and escrow partner hold those. We store their reference IDs and results.
- **Encrypt sensitive fields** we do keep (names, addresses, phone numbers, dates of birth) at the application level, using the helper in `apps/core/encryption.py`.
- **Documents are private.** Encrypted by the application before they reach object storage, accessed only through signed links that expire in 15 minutes, generated per request after a permission check, bound to the user they were issued to, and re-checked when opened. Every read re-verifies the document's SHA-256 before serving it. See D14 and `apps/documents/storage.py`.
- **Role-based access.** Buyers and sellers see only their own deals. Ops staff see only what they need: the "Ops" group (`apps/ops/migrations/0002_ops_group.py`) reads deals, money, documents, and integrations, and takes the ops actions, but edits nothing and can't see accounts. Staff outside it can't open documents. Every admin action is logged, on the deal's event log and in Django's admin history.
- **Consent log.** Every consent (terms of service, identity check, e-signature, data sharing) is a `DealEvent` with a timestamp and IP address.
- **Webhook signatures are always verified.** Unsigned or invalid webhooks are rejected and logged.
- **Secrets live in environment variables**, never in the repo. `.env` is gitignored. `.env.example` lists every variable with fake values.
- **The FTC Safeguards Rule applies** to us at launch. That means a written security program, access controls, encryption, monitoring, and an incident response plan. Keep `docs/security/` current.

---

## 9. AI assistant rules

The assistant (`apps/assistant/`) helps users understand the process, their documents, their fees, and their next steps.

**The assistant may:**

- Explain what each step of the deal means and what happens next
- Explain each document and each field on it in plain language, using the structured data we generated
- Explain fees and amounts using values from the ledger and rules engine
- Explain vehicle data (VIN decode, recalls, title check results) from our stored records
- Answer questions about the Maryland titling checklist using the rules engine

**The assistant must never:**

- Calculate or state any fee, tax, or amount that did not come from our own code
- State a law, rule, or requirement from its own general knowledge
- Read or interpret uploaded PDF contracts
- Sign, submit, fund, release, or trigger any action
- Use protected characteristics (race, religion, sex, age, national origin, and so on) or proxies like zip code in anything it says or suggests
- Promise outcomes or use the word "guarantee" (D13)
- Give legal advice. When a question needs a professional, it says so.

**How it works:**

1. `context.py` builds a structured JSON context for the current user and deal (state, terms, fees from the ledger, checklist steps from the rules engine, vehicle data).
2. `prompts/` holds versioned system prompts that instruct the model to answer only from that context and cite which part it used.
3. `guardrails.py` checks the response before it is shown (for example, rejecting any dollar amount that does not appear in the context).
4. If the context does not contain the answer, the assistant says it does not know and points to support.

---

## 10. Maryland rules engine

`apps/mva_guide/` holds everything state-specific. It is intentionally isolated so rules can change without touching deal logic.

- **RuleSet:** a named set of rules for a state (`maryland_v1`). Only one is active per state.
- **FeeRule:** a fee or tax. It is either a flat amount in cents, or a percentage in basis points (650 = 6.5%) with an optional minimum basis. Every fee carries a source URL, a source quote, and an effective date.
- **Requirement:** a form, inspection, or step, with `conditions` saying who it applies to (for example, emissions testing depends on county and fuel type).
- **ChecklistStep:** a user-facing step generated for a specific buyer. It snapshots its text and fees, so later rule edits never change a checklist someone is following.
- **BuyerChecklist:** the buyer's personal checklist after the deal closes, with their answers, the deal facts used, the fee estimate, and progress tracking.

**Every rule is sourced and effective-dated.** `FeeRule` and `Requirement` share `source_url`, `source_title`, `source_quote` (the verbatim supporting text), `source_checked_on`, `verification_status` (`sourced` until a person reviews it, then `reviewed`), `effective_from`, `effective_to` (inclusive, null means still in effect), and `effective_date_basis`. The basis says which date a rule is judged by: the excise tax uses the sale (contract) date, per the MVA, and everything else uses the date the buyer titles the car. When the law changes, give the old row an `effective_to` and add a new row. Never overwrite the old one. Maryland's notarized bill of sale requirement, repealed October 1, 2026, is modeled exactly this way.

**The engine** (`engine.py`) picks the rules in effect for a buyer, evaluates each requirement's `conditions`, and estimates fees in integer cents, rounded half up. Conditions are a small JSON rule language documented at the top of `engine.py`: `all`, `any`, and `not`, answer checks, and model-year or vehicle-age checks. It never runs code (`eval`). An unknown key is an error, and `Requirement.clean()` validates conditions on every admin save. When a fact is unknown (for example, the VIN never decoded a model year), a comparison on it is false, and conditions are written so that the unknown case shows the step rather than hides it. If a rule the engine needs has no row in effect, it raises `RuleError` rather than guessing.

**The interview flow** (`interview.py`) asks seven questions, one at a time: county, Maryland insurance, recent safety inspection, new or transferred plates, shipping weight, fuel type, and active-duty status. It then generates the exact steps, forms, estimated fees (each traced to its rule and source), and order. Only the buyer can generate or update it, and only after the deal is `closed`. Changing an answer rebuilds the steps and keeps the progress on steps that still apply.

**Rules for this app:**

- Every fee and requirement must have a source URL and an effective date. No source, no rule. The database enforces this with check constraints, and tests check the shipped fixture.
- Rules are loaded from `fixtures/maryland_v1.json` (`make seed`, safe to re-run: the fixture uses fixed UUIDs) and edited in Django Admin.
- Nothing in this app is legal advice. The UI says so.
- Every Maryland rule was checked against an official source on 2026-09-24 and is marked `sourced`. Each stays unverified until a person reviews it against its source and marks it `reviewed`. See `docs/maryland/sources.md` and section 18.

---

## 11. Frontend and PWA rules

- **Mobile first.** Design every screen for a phone held in one hand in a parking lot, then scale up.
- **Responsive dialog pattern.** Use `components/responsive-dialog.tsx`, which renders a shadcn Dialog on desktop and a swipeable Drawer (Vaul) on mobile. All confirmations, especially money actions, use it.
- **Safe areas.** The root layout sets `viewport-fit=cover`. Any element fixed to the bottom (like "Sign" or "Release funds" buttons) adds `padding-bottom: env(safe-area-inset-bottom)`. Without this, iPhone users in standalone mode cannot tap bottom buttons.
- **State-aware polling** lives in `hooks/use-deal.ts`:
  - Terminal states (`closed`, `cancelled`, `expired`, `refunded`): no polling
  - Handoff states (`funded`, `documents_signed`, `handoff_confirmed`, `funds_released`): poll every 3 seconds
  - Waiting states (`invited`, `parties_verified`, `vehicle_verified`, `terms_agreed`, `disputed`): poll every 15 seconds
  - `created`: poll every 15 seconds only while something is pending (an invite link out, or an identity check running)
  - Always refetch when the window regains focus
- **Idempotency keys** are created in `lib/idempotency.ts` when a money-action drawer opens and reused on every retry of that action.
- **Money display** always goes through `lib/money.ts`. Components never do math on money.
- **Types come from `lib/api/schema.d.ts`** (generated). Never hand-write API types.
- **Camera access** (ID capture, VIN barcode scanning) uses standard browser APIs and must have a manual entry fallback.
- **Install prompt.** Prompt users to add RightCar to their home screen at a natural moment (after creating or joining a deal), never on first visit. The app must work fully in a normal browser too. `components/pwa.tsx` does this: a real install button where the browser supports it, and the Share, then "Add to Home Screen" steps on iPhone Safari.
- **Service worker.** `public/sw.js` only shows `offline.html` when a page load fails. It never caches API responses, deal screens, or documents, so nobody is ever shown a stale money state. Bump its `CACHE` name when changing what it stores.
- **Accessibility.** Use the Radix-based shadcn components as provided. Every interactive element must be keyboard and screen reader accessible.

---

## 12. Repo map

```
rightcar/
├── CLAUDE.md                     # This file. Read first. Update with any architectural change.
├── README.md                     # Short public intro and quick start
├── .env.example                  # Every environment variable, with fake values
├── .gitignore
├── .gitattributes                # Keeps shell scripts LF, so they run inside Linux containers
├── render.yaml                   # Render Blueprint for the public demo: every service and its settings (D20)
├── docker-compose.yml            # Postgres, Redis, backend, celery worker, celery beat, frontend (its dev stage)
├── Makefile                      # Common commands (see section 15)
│
├── .github/
│   └── workflows/
│       └── ci.yml                # Lint, typecheck, and tests for backend and frontend
│
├── docs/
│   ├── decisions/                # Longer write-ups for decisions in section 3, if needed
│   ├── BUILD_LOG.md               # Dated log of changes and errors, updated every session (section 20)
│   ├── maryland/
│   │   └── sources.md            # Official sources for every Maryland rule and fee
│   ├── runbooks/                 # Ops guides, start at README.md: stuck-deal, dispute, failed-integration, flagged-vehicle, reconciliation, identity-check, plus phone-testing and deploy (Render and R2)
│   └── security/                 # Written security program, incident response plan
│
├── backend/
│   ├── Dockerfile                # python:3.12-slim, installs WeasyPrint C libraries first, collectstatic at build
│   ├── bin/                      # start-web.sh (migrate, load rules, gunicorn) and start-worker.sh (Celery worker plus beat), production only
│   ├── pyproject.toml            # Dependencies, ruff, mypy, and pytest config
│   ├── manage.py
│   │
│   ├── config/
│   │   ├── settings/
│   │   │   ├── base.py           # Shared settings, installed apps, adapter selection, fee settings
│   │   │   ├── dev.py            # Local development (mocks on, debug on)
│   │   │   ├── test.py           # Test runs (mocks on, fast password hashing)
│   │   │   └── prod.py           # Production (security headers, real adapters, Sentry)
│   │   ├── urls.py               # Root URL routing, API schema, admin, webhooks, document view links
│   │   ├── celery.py             # Celery app and beat schedule
│   │   └── wsgi.py
│   │
│   └── apps/
│       ├── core/                 # Shared building blocks used by every app
│       │   ├── money.py          # Cents helpers and display formatting
│       │   ├── encryption.py     # Fernet encryption: bytes/str helpers plus EncryptedTextField and EncryptedJSONField (used for names and every stored document, D14)
│       │   ├── demo.py           # is_demo_mode(): true while any identity, title, or escrow adapter is a mock (rule 14 in section 17)
│       │   ├── idempotency.py    # run_idempotent(), the retry-safe helper for money actions
│       │   ├── api.py            # Shared DRF exception handler (service errors to plain-language 4xx) and client_ip()
│       │   ├── tests/
│       │   └── models.py         # Base model with UUID primary key and timestamps, plus IdempotencyKey (Django only auto-imports models.py to discover models, so it has to live here even though the logic that uses it lives in idempotency.py)
│       │
│       ├── accounts/             # Users and authentication (D16)
│       │   ├── models.py         # User (email login, passwordless customers), PasskeyCredential, TOTPDevice
│       │   ├── passkeys.py       # WebAuthn registration and authentication (py_webauthn)
│       │   ├── totp.py           # Authenticator app codes (pyotp), with replay protection
│       │   ├── step_up.py        # Step-up auth for money actions (5 minute, per deal)
│       │   ├── admin.py          # User admin keyed on email, credentials read-only
│       │   ├── api/              # /api/auth/: register, sign in, passkeys, TOTP, step-up
│       │   └── tests/
│       │
│       ├── identity/             # Identity verification
│       │   ├── models.py         # VerificationRequest (stores provider reference and result only)
│       │   ├── services.py       # Start verification, handle result
│       │   └── adapters/         # base.py, mock.py, persona.py
│       │
│       ├── vehicles/             # VIN decode and title checks
│       │   ├── models.py         # Vehicle, TitleCheck
│       │   ├── services.py
│       │   └── adapters/         # vin_nhtsa.py (real), title_base.py, title_mock.py, title_vinaudit.py
│       │
│       ├── deals/                # The heart of the app
│       │   ├── models.py         # Deal, DealParty, DealTerms (versioned), DealEvent (append-only)
│       │   ├── states.py         # State list and allowed transitions (section 6.2)
│       │   ├── guards.py         # Guard checks for each transition (section 6.3)
│       │   ├── transitions.py    # transition(): the ONLY way to change deal state
│       │   ├── services.py       # Use cases: create deal, invite, accept terms, cancel, etc.
│       │   ├── rules.py          # Deal rules from settings: the inspection window and identity tries (D18, D19)
│       │   ├── tasks.py          # release_due_deals (the inspection window, D18), expiration later
│       │   ├── admin.py          # Read-only event log, safe ops actions that call transition()
│       │   ├── invites.py        # Signed 7-day invite links, invite_preview() (works signed out, D17), claim_invite()
│       │   ├── api/              # /api/deals/ and /api/invites/: actions.py (available_actions, what the caller can do now), serializers.py (build_deal_detail), views.py, urls.py
│       │   └── tests/            # factories.py, builders.py, test_states.py, test_guards.py, test_transitions.py, test_transition_edges.py, test_services.py, test_api.py (a full deal over HTTP), test_dispute_release.py, test_inspection_window.py
│       │
│       ├── payments/             # Escrow and ledger
│       │   ├── models.py         # LedgerAccount, LedgerTransaction, LedgerEntry, EscrowTransaction, ReconciliationIssue
│       │   ├── fees.py           # Fee calculation, reads settings only
│       │   ├── ledger.py         # Post balanced transactions, balance checks, the deal-lifecycle postings (funded, closed, refunded)
│       │   ├── admin.py          # Read-only ledger browser for ops
│       │   ├── reconciliation.py # Daily checks that our money records agree, flags ReconciliationIssue rows (partner comparison waits on a real partner)
│       │   ├── tasks.py          # reconcile_escrow, run daily by Celery beat
│       │   ├── adapters/         # escrow_base.py, escrow_mock.py
│       │   └── tests/            # test_ledger.py, test_fees.py, test_escrow.py, test_reconciliation.py
│       │
│       ├── documents/            # Bill of sale, odometer disclosure, signatures
│       │   ├── models.py         # Document (versioned, content hash, encrypted field snapshot), Signature (append-only, with audit data)
│       │   ├── services.py       # Generate from the recorded odometer, sign_document(), finalize, all via the outbox
│       │   ├── render.py         # HTML template plus data to PDF via WeasyPrint
│       │   ├── formatting.py     # Date and mileage display formats printed on documents
│       │   ├── storage.py        # Encrypted put/get with hash checks, 15-minute user-bound view links (D14)
│       │   ├── views.py, urls.py # /documents/view/<token>/, the only HTTP path to a stored document
│       │   ├── admin.py          # Read-only documents and signatures for ops, with fresh view links
│       │   ├── templates/documents/  # bill_of_sale.html, odometer_disclosure.html, plus shared _base, _signature_block, _audit_certificate
│       │   ├── adapters/         # esign_base.py, esign_builtin.py
│       │   └── tests/            # helpers.py, test_signing.py, test_storage_and_links.py, test_admin.py
│       │
│       ├── mva_guide/            # Maryland rules engine and buyer checklist
│       │   ├── models.py         # RuleSet, FeeRule, Requirement (sourced, effective-dated), ChecklistStep, BuyerChecklist
│       │   ├── engine.py         # Rules in effect, the conditions language, fee estimates in cents
│       │   ├── interview.py      # TurboTax-style questions, generate_checklist(), step progress
│       │   ├── api/              # /api/deals/<id>/checklist/: questions, answers, steps (buyer only)
│       │   ├── admin.py          # Where rules are maintained, checklists read-only
│       │   ├── fixtures/
│       │   │   └── maryland_v1.json  # Rules with sources, quotes, and effective dates (fixed UUIDs, safe to reload)
│       │   └── tests/            # conftest.py, test_rules_data.py, test_engine.py, test_interview.py, test_admin.py
│       │
│       ├── integrations/         # Outbox and inbound webhooks
│       │   ├── models.py         # OutboxMessage, InboundWebhook
│       │   ├── outbox.py         # enqueue() used inside transition()
│       │   ├── tasks.py          # Outbox sender and webhook processor
│       │   ├── admin.py          # Read-only, plus retry a failed outbox message and re-run a failed webhook
│       │   └── webhooks/         # Signature verification and endpoints per provider
│       │
│       ├── notifications/        # SMS, email, in-app messages
│       │   ├── services.py
│       │   ├── templates/
│       │   └── adapters/         # sms_mock.py, email_mock.py, twilio.py
│       │
│       ├── assistant/            # AI explanation layer
│       │   ├── context.py        # Builds structured context from our own data (roles only, never names or contact details)
│       │   ├── knowledge.py      # RightCar's own explanations of each state, action, and document (never a law)
│       │   ├── client.py         # LLM client interface, the mock (scriptable in tests), get_client()
│       │   ├── anthropic_client.py  # The real client: structured JSON replies, prompt caching, fallbacks "default", every failure becomes a friendly 503
│       │   ├── guardrails.py     # Response checks before display: amounts and percentages must be in the context, citations must exist, no "guarantee"
│       │   ├── services.py       # ask(): context, model, guardrails, answer. Stores nothing, logs why a reply was blocked
│       │   ├── prompts/          # Versioned system prompts (v1.md, v2.md is current). Never edit a used version, add a new one
│       │   ├── api/              # POST /api/assistant/ (optional deal_id, recent history capped), throttle scope "assistant"
│       │   └── tests/            # test_context.py, test_guardrails.py, test_api.py, test_anthropic_client.py (offline, no key needed)
│       │
│       └── ops/                  # Internal tools (build step 9, D18)
│           ├── models.py         # OpsDeal, a proxy of Deal that carries the ops action permissions
│           ├── attention.py      # Why a deal needs a person: the queues and the reasons shown, one source for both
│           ├── actions.py        # The only things ops can do: note, dispute, refund, cancel, expire (always through transition(), each needs a note)
│           ├── admin.py          # The ops queue, its deal page, the confirm-with-a-note page, reconciliation issues and "Run reconciliation now"
│           ├── templates/admin/ops/  # confirm_action.html, reconciliationissue_change_list.html
│           ├── migrations/       # 0002_ops_group.py creates the "Ops" group and its permissions
│           └── tests/            # test_actions.py, test_attention.py, test_admin.py (pages render, permissions hold)
│
└── frontend/
    ├── package.json
    ├── next.config.ts            # Proxies /api and /documents to Django (D15), allowedDevOrigins for tunnels
    ├── vitest.config.mts         # Unit tests for the pure logic in lib/ and hooks/
    ├── tests/                    # money, polling, deal UI logic, safe redirects, invite links, assistant
    ├── tailwind.config.ts        # Design tokens: colors, spacing, typography
    ├── components.json           # shadcn/ui config
    ├── public/
    │   ├── manifest.webmanifest  # PWA manifest
    │   ├── sw.js                 # Service worker: offline page only, never caches /api or /documents
    │   ├── offline.html          # Self-contained page shown when a screen can't load offline
    │   └── icons/                # SVG source, PNGs for Android and iOS (apple-touch-icon), maskable variant
    │
    ├── app/                      # Next.js App Router
    │   ├── layout.tsx            # Root layout, viewport-fit=cover, providers, app shell
    │   ├── providers.tsx         # TanStack Query and toasts
    │   ├── page.tsx              # Landing page
    │   ├── (auth)/               # login (passkey, or email plus code), register (then passkey or authenticator setup)
    │   ├── join/[token]/         # Opening an invite link: a preview anyone can see (D17), then sign in or register, then Join
    │   ├── deals/
    │   │   ├── page.tsx          # My deals
    │   │   ├── new/              # Start a deal (role, VIN, asking price)
    │   │   └── [dealId]/
    │   │       ├── page.tsx      # Deal overview and current step
    │   │       ├── verify/       # Identity verification step
    │   │       ├── terms/        # Review and accept terms
    │   │       ├── fund/         # Buyer funds escrow (step-up auth)
    │   │       ├── handoff/      # Odometer, signing, handoff confirmation
    │   │       ├── release/      # Buyer releases funds (step-up auth), with the inspection window countdown
│   │       ├── return/       # Seller confirms the car is back after a problem, refunding the buyer (step-up auth, D18)
    │   │       └── assistant/    # The assistant for this deal ("Ask about this deal" on the overview)
    │   ├── checklist/[dealId]/   # Maryland titling checklist and interview
    │   ├── assistant/            # The assistant for general questions about RightCar
    │   └── settings/security/    # Passkeys and authenticator app
    │
    ├── components/
    │   ├── ui/                   # shadcn/ui components (owned code)
    │   ├── responsive-dialog.tsx # Dialog on desktop, Drawer on mobile
    │   ├── app-shell.tsx         # Header, demo-mode banner, the phone-width column
    │   ├── pwa.tsx               # Service worker registration and the install prompt (after creating or joining a deal)
    │   ├── auth/                 # Credential setup: passkey first, authenticator app (QR code) fallback
    │   ├── assistant/            # assistant-chat.tsx: the chat, suggested questions, "based on" line, simulated label
    │   └── deal/                 # deal-screen (load, guard, back link), header, timeline, next step, invite, fee breakdown, money-action (idempotency key plus step-up)
    │
    ├── hooks/
    │   ├── use-deal.ts           # TanStack Query hook with state-aware polling
    │   └── use-session.ts        # Who is signed in, and useRequireSession() for protected screens
    │
    └── lib/
        ├── api/
        │   ├── client.ts         # Fetch wrapper, auth, idempotency header
        │   ├── schema.d.ts       # GENERATED by `make types`. Do not edit.
        │   ├── auth.ts           # Sign-in, passkeys (@simplewebauthn/browser), TOTP, step-up
        │   ├── deals.ts          # Deal API calls
        │   ├── assistant.ts      # Ask the assistant
        │   └── checklist.ts      # Titling checklist API calls
        ├── money.ts              # Cents to display formatting, and dollar input to cents
        ├── idempotency.ts        # UUID creation per money action
        ├── deal-states.ts        # State labels, descriptions, and step order for the UI
        ├── deal-actions.ts       # Label and screen for each server-side available action
        ├── deal-progress.ts      # "What is this deal waiting on", in plain words
        ├── assistant.ts          # History sent with a question, suggested questions, plain-word labels for cited sections
        ├── invite-message.ts     # sms: and mailto: links so the creator sends the invite from their own phone (RightCar doesn't send it yet)
        └── navigation.ts         # safeNextPath(): same-site redirects only after sign-in
```

---

## 13. "Where do I go to..." quick reference

| I need to... | Go to |
|---|---|
| Add or change a deal state | `backend/apps/deals/states.py`, then everything listed in section 6.4 |
| Change what a transition requires | `backend/apps/deals/guards.py` plus its tests |
| Change how state changes are written | `backend/apps/deals/transitions.py` (be very careful) |
| Add a deal feature (like a new action) | `backend/apps/deals/services.py`, `backend/apps/deals/api/` (the endpoint, plus `actions.py` so the button appears), then `make types` |
| Change what a deal looks like to the frontend | `backend/apps/deals/api/serializers.py` (`build_deal_detail`), then `make types` |
| Change invite links | `backend/apps/deals/invites.py` |
| Change fee amounts | Settings (`BUYER_FEE_CENTS`, `SELLER_FEE_CENTS`) in `backend/config/settings/base.py` or env vars |
| Change fee logic | `backend/apps/payments/fees.py` |
| Change the inspection window or identity tries | `INSPECTION_WINDOW_HOURS`, `IDENTITY_MAX_ATTEMPTS` (settings or env vars), read through `backend/apps/deals/rules.py` |
| Change what a buyer can report after the handoff | `HANDOFF_PROBLEM_REASONS` in `backend/apps/deals/services.py` and `HANDOFF_PROBLEM_LABELS` in `frontend/lib/deal-actions.ts` |
| Record a new kind of money movement | `backend/apps/payments/ledger.py` plus tests that it balances |
| Swap the escrow provider | Add an adapter in `backend/apps/payments/adapters/`, select it in settings |
| Swap the identity provider | `backend/apps/identity/adapters/`, select it in settings |
| Change the title check provider | `backend/apps/vehicles/adapters/` |
| Add or fix a webhook | `backend/apps/integrations/webhooks/` and `backend/apps/integrations/tasks.py` |
| Debug a stuck deal | The ops queue (`/admin/ops/opsdeal/`), then `docs/runbooks/README.md` |
| Change what puts a deal in the ops queue | `backend/apps/ops/attention.py` plus `test_attention.py` |
| Add or change an ops action | `backend/apps/ops/actions.py` (the rules), `admin.py` (the button), a permission on `OpsDeal` plus the "Ops" group, and its runbook |
| Change what reconciliation checks | `backend/apps/payments/reconciliation.py` and `docs/runbooks/reconciliation.md` |
| Give someone ops access | `docs/runbooks/README.md` (staff, "Ops" group, not superuser) |
| Change the bill of sale or odometer form | `backend/apps/documents/templates/documents/` |
| Change how PDFs are generated | `backend/apps/documents/render.py` |
| Change the signing rules or consent text | `backend/apps/documents/services.py` (`sign_document()`, `CONSENT_TEXT`) |
| Change how documents are stored or how view links work | `backend/apps/documents/storage.py` and `views.py` (read D14 first) |
| Encrypt a new sensitive field | `EncryptedTextField` / `EncryptedJSONField` from `backend/apps/core/encryption.py` |
| Update a Maryland fee or rule | Django Admin for `mva_guide`, and `fixtures/maryland_v1.json`, with a source URL and quote. For a law change, end the old row (`effective_to`) and add a new one, see section 10. Record the source in `docs/maryland/sources.md` |
| Add a new kind of checklist condition | `backend/apps/mva_guide/engine.py` (`validate_condition` and `_evaluate`) plus tests |
| Change the buyer checklist questions | `backend/apps/mva_guide/interview.py` |
| Change what the AI knows about a deal | `backend/apps/assistant/context.py` |
| Change how the AI behaves | `backend/apps/assistant/prompts/` and `guardrails.py` |
| Change the model, its effort, or the assistant's rate limit | `AI_MODEL`, `AI_EFFORT`, and `AI_THROTTLE_RATE` (settings or env vars) |
| Change how the assistant calls Claude | `backend/apps/assistant/anthropic_client.py` |
| Change the assistant screen or its suggested questions | `frontend/components/assistant/assistant-chat.tsx` and `frontend/lib/assistant.ts` |
| Change passkey or MFA behavior | `backend/apps/accounts/passkeys.py`, `totp.py`, and `step_up.py` |
| Map a new service error to an HTTP status | `_SERVICE_ERRORS` in `backend/apps/core/api.py` |
| Change notifications or message text | `backend/apps/notifications/` |
| Add an ops admin tool | `backend/apps/ops/` |
| Change a deal screen | `frontend/app/deals/[dealId]/` (shared loading and guards in `components/deal/deal-screen.tsx`) |
| Change a button label for a deal action | `frontend/lib/deal-actions.ts` |
| Change what a waiting screen says | `frontend/lib/deal-progress.ts` |
| Change the money-action drawer or step-up prompt | `frontend/components/deal/money-action.tsx` |
| Change polling speed | `frontend/hooks/use-deal.ts` |
| Change how money is displayed | `frontend/lib/money.ts` |
| Change a state's label in the UI | `frontend/lib/deal-states.ts` |
| Add a UI component | `npx shadcn@latest add <component>` into `frontend/components/ui/` |
| Change colors, spacing, fonts | `frontend/tailwind.config.ts` |
| Change PWA name or icons | `frontend/public/manifest.webmanifest` and `frontend/public/icons/` (regenerate the PNGs from the SVGs, see `docs/BUILD_LOG.md`, and the iOS icon in `app/layout.tsx` metadata) |
| Change offline behavior | `frontend/public/sw.js` and `offline.html` (read section 11 first) |
| Add an environment variable | `.env.example`, settings, and section 14 of this file |
| Change CI | `.github/workflows/ci.yml` |
| Change local services | `docker-compose.yml` |
| Test on real phones (HTTPS tunnel for passkeys) | `docs/runbooks/phone-testing.md` |
| Deploy the public demo, or change how it runs | `render.yaml`, `backend/bin/`, `backend/config/settings/prod.py`, then `docs/runbooks/deploy.md` |

---

## 14. Environment variables

All variables are listed in `.env.example`. Never commit real values.

| Variable | Purpose |
|---|---|
| `DJANGO_SETTINGS_MODULE` | `config.settings.dev`, `test`, or `prod` |
| `DJANGO_SECRET_KEY` | Django secret key |
| `DATABASE_URL` | PostgreSQL connection string |
| `REDIS_URL` | Celery broker and cache |
| `FIELD_ENCRYPTION_KEY` | Secret for field-level and document encryption. Any high-entropy string (the Fernet key is derived from it with HKDF). Required in prod, and changing it makes every stored document and encrypted field unreadable. Generate with `python -c "import secrets; print(secrets.token_urlsafe(32))"` |
| `ALLOWED_HOSTS` | Comma-separated hostnames |
| `FRONTEND_ORIGIN` | For CORS and passkey relying party origin |
| `WEBAUTHN_RP_ID` | Passkey relying party ID (the domain) |
| `AUTH_THROTTLE_RATE` | Rate limit on every endpoint that checks a sign-in code or passkey. Default `20/min` |
| `BUYER_FEE_CENTS` | Default `9900` |
| `INSPECTION_WINDOW_HOURS` | How long the buyer has after the handoff to release or report a problem before the money releases on its own (D18). Locked into each terms version. Default `48` |
| `IDENTITY_MAX_ATTEMPTS` | Identity checks per person per deal before the deal is cancelled (D19). Default `3` |
| `SELLER_FEE_CENTS` | Default `9900` |
| `IDENTITY_ADAPTER` | `mock` or `persona` |
| `TITLE_ADAPTER` | `mock` or `vinaudit` |
| `ESCROW_ADAPTER` | `mock` (real provider not chosen) |
| `ESIGN_ADAPTER` | `builtin` or a provider |
| `SMS_ADAPTER` / `EMAIL_ADAPTER` | `console` or a provider |
| `AI_ADAPTER` | `mock` or `anthropic` |
| `ANTHROPIC_API_KEY` | Only if `AI_ADAPTER=anthropic` |
| `AI_MODEL` | The Claude model the real assistant uses. Default `claude-sonnet-5-5` (chosen over Opus 5.5 on cost, see `docs/BUILD_LOG.md` 2026-10-02) |
| `AI_EFFORT` | How much the model thinks before answering (`low` to `max`). Default `medium` |
| `AI_THROTTLE_RATE` | Questions per person to the assistant, each one costs money with the real client. Default `10/min` |
| `STORAGE_BUCKET`, `STORAGE_ENDPOINT`, `STORAGE_ACCESS_KEY`, `STORAGE_SECRET_KEY` | S3-compatible storage |
| `SENTRY_DSN` | Error tracking (empty disables) |
| `MOCK_WEBHOOK_SECRET` | Signs the mock partners' simulated webhooks. Any long random string in a deployed environment, since the webhook endpoints are public. Render generates it |
| `RENDER_EXTERNAL_HOSTNAME` | Set by Render itself, never by us. `prod.py` adds it to `ALLOWED_HOSTS` so the API's own address always works |
| `BACKEND_INTERNAL_URL` | Where the Next.js server reaches Django to proxy `/api` and `/documents` (D15). The browser never uses it |
| `DEV_ALLOWED_ORIGINS` | Extra hostnames allowed to load the Next.js dev server, for example an HTTPS tunnel for phone testing |

---

## 15. Commands

These are Makefile targets. Build step 1 creates the Makefile.

| Command | What it does |
|---|---|
| `make up` | Start all services with Docker Compose |
| `make down` | Stop all services |
| `make migrate` | Run Django migrations |
| `make superuser` | Create a Django admin user |
| `make seed` | Load Maryland rules fixture and demo data |
| `make test` | Run backend and frontend tests |
| `make lint` | Run ruff, mypy, ESLint, and TypeScript checks |
| `make types` | Regenerate the OpenAPI schema and `frontend/lib/api/schema.d.ts` |
| `make shell` | Open a Django shell |
| `make logs` | Follow logs for all services |

---

## 16. Build order and definition of done

Work through these in order. Each step should be finished, tested, and demoable before starting the next.

1. **Scaffold.** Repo structure from section 12, Docker Compose, Makefile, backend and frontend skeletons, settings split, `.env.example`, CI.
   *Done when:* `make up` runs everything, CI passes, Django admin loads, Next.js home page loads.
2. **Deal state machine.** Models, `states.py`, `guards.py`, `transitions.py`, event log.
   *Done when:* every allowed transition is tested, every disallowed transition is tested and rejected, events are written for every change.
3. **Ledger and fees.** Integer cents, balanced transactions, fee calculation from settings.
   *Done when:* tests prove every transaction balances and fees are never hardcoded.
4. **Adapters, outbox, webhooks, idempotency.** Mock identity, title, and escrow. Outbox sender. Webhook storage and processing. Idempotency keys.
   *Done when:* a full deal can run from `created` to `closed` using only mocks and simulated webhooks, and duplicate webhooks and duplicate requests have no effect.
5. **Documents and signing.** Templates, WeasyPrint rendering, storage, built-in signing with audit data.
   *Done when:* signed PDFs are generated, hashed, stored privately, and viewable through expiring links.
6. **Maryland rules engine and checklist.** Models, fixture with sources, interview flow.
   *Done when:* a buyer's answers produce the right steps, and every rule has a source.
7. **Frontend flows.** Auth with passkeys, deal screens, responsive dialogs, polling, generated types, PWA setup.
   *Done when:* two people on two phones can complete a mock deal, and each screen updates within a few seconds of the other.
8. **AI assistant.** Context builder, prompts, guardrails, mock and real clients.
   *Done when:* the assistant answers only from context and refuses to invent amounts or rules.
9. **Ops tools.** Admin views and runbooks for stuck deals, disputes, and reconciliation.
   *Done when:* every "something went wrong" scenario has an admin path and a runbook.
10. **Portfolio deploy.** Render, with mocks on (D20).
    *Done when:* a public demo runs end to end with a clear "demo mode, no real money" banner.

---

## 17. Working rules for Claude Code and developers

1. **Read this file first** every session. Follow the build order in section 16.
2. **Comment everything.** Every file starts with a short comment explaining its purpose. Every function and class has a docstring or comment explaining what it does and why. Non-obvious lines get inline comments. The project owner wants code that someone can learn from by reading it.
3. **Style rule: never use em dashes** in any text, including code comments, docs, commit messages, and UI copy. Use commas, periods, colons, or rewrite the sentence.
4. **UI copy is human and conversational.** Plain language, no jargon without an explanation.
5. **Never change deal state outside `transition()`.** Not in views, tasks, admin, scripts, or tests (tests call `transition()` too).
6. **Never update or delete `DealEvent` rows.**
7. **Never use floats for money.**
8. **Never call an external service inside a request handler or inside `transition()`.** Use the outbox.
9. **Never hardcode fees, taxes, or Maryland rules** outside the settings and the rules engine.
10. **Never import a specific provider** from business logic. Use the adapter factory.
11. **Never store ID images, SSNs, or bank account numbers.**
12. **Tests are required** for every state transition, guard, ledger posting, and money endpoint. Run `make test` and `make lint` before every commit.
13. **Run `make types`** after any API change, and commit the regenerated file.
14. **Mocks are clearly labeled.** Anything simulated must say so in the UI while demo mode is on.
15. **Small, focused commits** with clear messages describing what changed and why.
16. **Update `CLAUDE.md` and `README.md` continuously, not just at milestones.** The moment an architectural decision changes, an app or environment variable is added, or the repo map changes, update `CLAUDE.md` in the same commit. Check off `README.md` build-progress items the moment they are actually done and verified, not when the code is merely started. See section 20.
17. **When unsure about a legal or Maryland-specific detail, do not guess.** Add it to section 18 and leave a clear `TODO(verify)` comment.
18. **Log changes and errors as you go**, in `docs/BUILD_LOG.md` (section 20). This is separate from the decision log: it is a terse, dated running record of what happened each session, including anything that cost real time to diagnose, so the next session does not rediscover the same problem from scratch.

---

## 18. Open items and things to verify

Checkboxes for these items are tracked in `README.md` (so there is one place progress lives). This section holds the full detail behind each one.

### Business and legal (owner action)

- **Attorney consult.** Bring the exact flow: both parties verified, buyer funds a licensed escrow partner, both sign bill of sale and odometer disclosure at handoff, escrow releases at handoff, flat fee from both parties, buyer titles the car at the MVA using our checklist. Ask: does any part trigger Maryland licensing? What can we legally say about title verification? Does signing after funding work (D12)?
- **Title Service Agent license.** Does it allow filing for a transaction we facilitated without being the dealer of record? (Affects v2 only.)
- **Escrow partner.** Must support: ACH or bank-link funding for $30,000+, weekend availability, fast verification, vehicle transactions, an API with webhooks, and clear fees. Compare several providers, and confirm whether each actually holds funds as escrow or only moves money.
- **Escrow fee handling.** Absorbed into the $198 or passed through? This decides profitability.
- **Persona startup program terms** (unverified).
- **E-signature consent.** Does the consent each signer gives (`CONSENT_TEXT` in `apps/documents/services.py`, stored verbatim on every `Signature`) satisfy the federal E-SIGN Act and Maryland's electronic transactions law for consumer signatures? In particular, is a separate up-front consent to do business electronically required before the first signature?
- **Legal names on documents.** The bill of sale and odometer disclosure currently print each party's account name. They should print the legal name returned by the identity provider, which is not stored yet (`DealParty` has no legal-name field). Needed before launch, not before the demo.
- **Account recovery.** A customer who loses every passkey and their authenticator app has no way back in yet. Needs a recovery flow (probably re-running identity verification) before launch. See D16.
- **Email ownership.** Registering doesn't prove the person owns the email address. Harmless for the demo, because deals are joined by a signed invite link, but needed before launch.
- **SMS step-up.** D8 allows SMS as a last resort. Not built, because no SMS adapter exists yet.
- **Invite delivery.** RightCar doesn't send invite links itself yet. The creator sends them from their own phone ("Text it" and "Email it" open Messages or Mail with the invite filled in, `frontend/lib/invite-message.ts`). Real sending waits on the SMS and email adapters in `apps/notifications/`.
- **Per-state timeout durations.** How long an unresponsive deal sits in each state (`created`, `invited`, and so on) before it auto-expires is not defined anywhere yet. Needed before `apps/deals/tasks.py`'s expiration sweep can be written and scheduled in `config/celery.py`'s `beat_schedule`. Until then, ops sees deals with no progress in 3 days (`apps/ops/attention.py`) and expires them by hand.
- **Automatic release (D18).** Is releasing the buyer's money automatically when the 48-hour inspection window ends, disclosed in the terms both accept, fine in Maryland? Is 48 hours the right length? Ask the attorney, and check the chosen escrow partner supports a timed release.
- **Undoing a sale after the handoff (D18).** When the buyer returns the car after a problem, the title was already signed over (and maybe taken to the MVA). What paperwork reverses it? Ask the attorney.
- **A buyer who neither releases nor returns the car (D18).** After a problem reported inside the window, the money stays held. The intended escalation is the escrow partner's own dispute process, with outside arbitration in the terms of service as the fallback. Confirm with the attorney and the escrow partner.
- **After a declined identity check (D19).** Can that person start or join other deals? Should support be able to review a decline?

### Maryland facts to verify with official sources (MVA, Maryland Code)

Checked against official sources on 2026-09-24 in build step 6. Details and links are in `docs/maryland/sources.md`, and each rule is in `fixtures/maryland_v1.json` with its source quote. "Sourced" means an official page says so. A person still has to review each rule and mark it `reviewed` in admin.

- **Sourced:** excise tax. 6.5% of the price with a $640 minimum basis, effective July 1, 2025, based on the contract date. A notarized VR-181 is needed until October 1, 2026 when a car under seven years old sells for more than $500 below book value.
- **Sourced:** title fee ($200) and passenger car registration by shipping weight ($120.50 / $125.50 / $191.50).
- **Sourced:** a Maryland State Inspection is required before titling, and the certificate is valid 90 days.
- **Sourced:** emissions testing (VEIP) covers 14 jurisdictions, with exemptions, and a new owner gets a notice about four months after registration.
- **Sourced:** plates stay with the seller, who removes and returns them.
- **Partly sourced:** what a seller should do on sale day. The MVA says to remove and return the plates. Other liability protections are still open.
- **Sourced:** recommended bill of sale contents (the RightCar template has them all), and that the MVA's own VR-181 form only matters for the notarized case above.
- **Sourced:** odometer disclosure. Federal 49 CFR 580.17 exempts model year 2010 and older, and requires disclosure for 20 years on 2011 and newer. Still open: whether Maryland adds its own form.
- **Sourced:** driving the car home. There's a 30-day temporary registration, and the seller's plates can't be used.
- Ask a dealership title clerk how private party Maryland titles commonly go wrong (owner action)

Open details from the sourcing, each a `TODO(verify)` in the rule's `notes`:

- **Registration term.** The MVA fee schedule prints one amount per weight class without naming the term. Which term does that amount cover for a new registration? Also, does exactly 3,500 lbs fall in the lower class or the middle one?
- **Excise tax rounding.** Does the MVA round to the cent or to the dollar?
- **Seven years old.** How the MVA counts "seven years old or older". The engine uses sale year minus model year.
- **Excise basis after the repeal.** After the notarized bill of sale repeal (October 1, 2026), how does the MVA decide between price and book value for newer cars?
- **Plate transfer fee.** How the registration fee difference on a plate transfer is charged. The estimate includes only the $15 fee.
- **Odometer rule expiry.** Before 2031, the odometer condition needs updating, because model year 2011 cars start aging out of the 20-year rule then.

---

## 19. Glossary

| Term | Meaning |
|---|---|
| **Facilitator** | RightCar's model: we help the sale happen but are never the buyer, seller, or holder of funds |
| **Pass-through dealer** | A licensed dealer that buys and immediately resells a car. We rejected this model (D1). |
| **Escrow** | A licensed third party holds the buyer's money until conditions are met |
| **Lien** | A lender's legal claim on a car until the loan is paid off. v1 excludes cars with liens. |
| **NMVTIS** | National Motor Vehicle Title Information System, a federal title history database accessed through approved providers |
| **VIN** | Vehicle Identification Number |
| **NHTSA vPIC** | Free government API that decodes VINs |
| **MVA** | Maryland Motor Vehicle Administration |
| **TT&L** | Tax, title, and license (registration and tags) |
| **VEIP** | Maryland's Vehicle Emissions Inspection Program |
| **Title Service Agent** | A Maryland-licensed business that processes MVA paperwork for others |
| **State machine** | A defined list of states and the only allowed moves between them |
| **Guard** | A condition that must be true before a transition is allowed |
| **Event log** | Append-only record of everything that happened in a deal |
| **Outbox** | Table of pending external calls written in the same transaction as a state change |
| **Idempotency key** | A unique ID that makes a repeated request safe to retry |
| **Double-entry ledger** | Accounting where every movement has matching debits and credits that sum to zero |
| **Adapter** | A class that hides a specific provider behind a common interface |
| **Step-up auth** | Extra verification (passkey or code) required right before a sensitive action |
| **Passkey / WebAuthn** | Passwordless, phishing-resistant login using Face ID, fingerprint, or a device PIN |
| **PWA** | Progressive Web App, a website that installs and behaves like a native app |
| **FTC Safeguards Rule** | Federal rule requiring a security program for businesses handling consumer financial data |

---

## 20. Build log and change tracking

`CLAUDE.md` and `README.md` are only useful if they stay accurate as the build progresses, not just at milestones. Each document has a specific job:

- **`CLAUDE.md`** owns the decision log (section 3) for architectural decisions, and the repo map (section 12) and "where do I go to" table (section 13) for structure. Update it in the same commit as the change, per rule 16 in section 17.
- **`README.md`** owns the checkbox progress tracker in "Build progress." Check items off the moment they are actually done and verified, not when the code is merely started.
- **`docs/BUILD_LOG.md`** is the running, dated log for everything that does not rise to an architectural decision: what changed in a session, errors hit and how they were resolved, dead ends tried and abandoned. Newest entry first, one entry per session or per notable change, in this shape:

  ```
  ## 2026-09-23
  - Scaffolded backend/frontend skeletons (build step 1).
  - Error: WeasyPrint failed to import in the Docker image because Pango wasn't installed.
    Fixed by adding the OS package install step to backend/Dockerfile before pip install.
  - Decision: chose pnpm over npm for the frontend, see CLAUDE.md section 4.
  ```

- The build log is not a decision log: entries can be terse, they do not need a "why it changed" writeup like section 3, and they are never edited after the fact except to fix a typo. If something logged here turns out to be an actual architectural decision, promote it into section 3 and have the log entry reference it instead of duplicating it.
- Log anything that cost real time to diagnose: a broken build, a wrong assumption, a library version mismatch, a provider quirk, a mock that did not match the real provider's behavior. The point is that the next session, human or Claude Code, does not rediscover the same problem from scratch.