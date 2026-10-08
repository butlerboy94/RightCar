# RightCar

**Status: in development.** Portfolio build running on mock services. No real money moves.

Maryland-first platform that makes private party car sales (person to person) safe, transparent, and simple.

Buyers and sellers who already found each other anywhere (Facebook Marketplace, Craigslist, word of mouth) bring their deal into RightCar. RightCar verifies both people, checks the vehicle's title history, generates and collects signatures on the required documents, holds the buyer's money through a licensed escrow partner until the handoff, releases funds to the seller, and then walks the buyer step by step through titling and registering the car in Maryland.

RightCar is a **pure facilitator**: it never owns the car and never holds the money itself. A licensed escrow partner holds the funds, and the buyer and seller remain the legal parties to the sale.

> **Full architecture, decision log, and rules live in [`CLAUDE.md`](./CLAUDE.md).** It is the single source of truth for this codebase, read it before making any change that touches architecture, money, state, or security. This README is the product overview and the progress tracker; `CLAUDE.md` is the "why" and the "how."

---

## Table of contents

- [Guiding principles](#guiding-principles)
- [v1 scope](#v1-scope)
- [Business model](#business-model)
- [Tech stack](#tech-stack)
- [The deal, end to end](#the-deal-end-to-end)
- [Build progress](#build-progress)
- [Open items before launch](#open-items-before-launch)
- [Repo layout](#repo-layout)
- [Getting started](#getting-started)
- [Working rules](#working-rules)
- [License](#license)

---

## Guiding principles

- **The customer is in control.** Nothing is submitted, signed, funded, or released without the customer's explicit action.
- **Every number is explained.** Any price, fee, or amount can be traced back to where it came from.
- **Every document is explained** in plain language before signing.
- **The AI shows its work** and cites its sources.
- **No surprises.** The fee is shown up front. Agreed terms must match the documents.
- **Educate, don't steer.** We lay out options. The customer decides.

---

## v1 scope

### Included

- Maryland only, private party sales only
- Sellers who have the title in hand with no liens
- Buyers paying cash or using outside pre-approved financing
- Identity verification for both parties
- VIN decode (NHTSA vPIC) and title history check (NMVTIS-approved provider)
- Offers and final terms agreed in writing inside the app
- Licensed escrow partner holding the buyer's funds
- E-signed bill of sale and odometer disclosure at handoff
- Handoff confirmation by both parties, then funds released to the seller
- TurboTax-style guided Maryland titling and registration checklist for the buyer
- AI assistant that explains the process, documents, and fees using RightCar's own data only
- Internal ops tools for stuck, flagged, and disputed deals

### Explicitly out of scope for v1

- Cars with liens or loan payoffs *(v2)*
- Financing offered through RightCar *(v2)*
- Filing title or registration at the MVA on the buyer's behalf *(v2, pending legal answer)*
- Pre-purchase inspection scheduling *(v2)*
- Dealer listings, dealer subscriptions, or the marketplace *(later)*
- Leases *(later)*
- States other than Maryland *(later, one at a time)*
- Native iOS or Android apps *(later, if ever)*

Full reasoning for every decision above lives in the [decision log](./CLAUDE.md#3-decision-log) in `CLAUDE.md`.

---

## Business model

- **$99** from the buyer and **$99** from the seller, collected only when the deal completes (at escrow release)
- **No fee** if the deal is cancelled or expires
- Fee amounts live in configuration, never hardcoded in business logic
- RightCar never owns the car and never holds the money

---

## Tech stack

| Layer | Choice | Why (short version) |
|---|---|---|
| Backend | Python 3.12, Django + DRF | Built-in admin for ops tooling, mature ORM/transactions |
| Database | PostgreSQL 16 | ACID transactions, row locking, constraints |
| Background jobs | Celery + Redis | Outbox delivery, webhooks, retries, PDFs |
| PDFs | WeasyPrint | HTML/CSS templates rendered to PDF |
| Auth | Passkeys (WebAuthn) first, TOTP fallback, SMS as a last resort | Passwordless, phishing-resistant, no SIM-swap risk |
| File storage | S3-compatible (Cloudflare R2 for portfolio, AWS S3 at launch) | Encrypted at rest, short-lived presigned URLs |
| Error tracking | Sentry | Visibility into failures in every environment except test |
| API types | drf-spectacular → openapi-typescript | Django's OpenAPI schema generates the frontend's TypeScript types, so the two never drift |
| Frontend | Next.js (App Router) + TypeScript (strict) | Server rendering, strict types protect money display |
| Styling / UI | Tailwind CSS, shadcn/ui | Fast solo development, accessible components we own |
| Mobile | Progressive Web App | One codebase, installable, no app store cycles |
| Server state | TanStack Query | State-aware polling instead of streaming |
| Infra (local) | Docker Compose | One command for Postgres, Redis, Django, Celery, Next.js |
| Infra (launch) | AWS (ECS or similar) | Meets FTC Safeguards Rule requirements |

Every outside service (identity, title history, escrow, e-signature, SMS, email, AI) sits behind an adapter with a mock and a real implementation, so nothing depends on a provider being chosen yet. See [D10](./CLAUDE.md#d10-every-outside-service-behind-an-adapter) and the [adapters table](./CLAUDE.md#4-tech-stack-and-reasoning) in `CLAUDE.md`.

---

## The deal, end to end

```
created → invited → parties_verified → vehicle_verified → terms_agreed
   → funded → documents_signed → handoff_confirmed → funds_released → closed
```

Side states: `cancelled`, `expired`, `disputed`, `refunded`. State changes only ever happen through one function, `transition()`, which locks the row, writes the new state, writes an event, and writes any outbox messages in a single database transaction. Full state machine, guards, and triggers are in [section 6 of `CLAUDE.md`](./CLAUDE.md#6-the-deal-state-machine).

---

## Build progress

Tracking the build order from [section 16 of `CLAUDE.md`](./CLAUDE.md#16-build-order-and-definition-of-done). Each step should be finished, tested, and demoable before the next one starts. Check items off as they're completed.

### 1. Scaffold
- [x] Repo structure (backend, frontend, docs)
- [x] Docker Compose (Postgres, Redis, backend, celery worker, celery beat, frontend)
- [x] Makefile with common commands
- [x] Backend and frontend skeletons
- [x] Settings split (dev / test / prod)
- [x] `.env.example` with every variable
- [x] CI pipeline (GitHub Actions)
- [x] **Done when:** `make up` runs everything, CI passes, Django admin loads, Next.js home page loads (verified locally with `docker compose up --build -d`, see `docs/BUILD_LOG.md`; CI itself runs on the next push)

### 2. Deal state machine
- [x] Models: `Deal`, `DealParty`, `DealTerms`, `DealEvent`
- [x] `states.py` (allowed transitions)
- [x] `guards.py` (guard conditions per transition)
- [x] `transitions.py` (the only way to change deal state)
- [x] Append-only event log
- [x] **Done when:** every allowed transition is tested, every disallowed transition is tested and rejected, events are written for every change (42 tests, every edge in the graph covered, see `docs/BUILD_LOG.md`)

### 3. Ledger and fees
- [x] Integer-cents money handling throughout
- [x] Balanced double-entry ledger transactions
- [x] Fee calculation from settings (`BUYER_FEE_CENTS`, `SELLER_FEE_CENTS`)
- [x] **Done when:** tests prove every transaction balances and fees are never hardcoded (55 tests total, see `docs/BUILD_LOG.md`)

### 4. Adapters, outbox, webhooks, idempotency
- [x] Mock identity adapter
- [x] Mock title history adapter (plus a real VIN decode adapter, NHTSA vPIC, real from day one)
- [x] Mock escrow adapter
- [x] Outbox sender (Celery)
- [x] Inbound webhook storage + idempotent processing
- [x] Idempotency keys on money actions (`run_idempotent()`, not yet wired to an API endpoint, that lands with the endpoints themselves in build step 7)
- [x] **Done when:** a full deal can run from `created` to `closed` using only mocks and simulated webhooks, and duplicate webhooks/requests have no effect (83 tests total, see `docs/BUILD_LOG.md`)

### 5. Documents and signing
- [x] Bill of sale template (wording still `TODO(verify)` against Maryland requirements, see open items)
- [x] Odometer disclosure template (same)
- [x] WeasyPrint HTML → PDF rendering
- [x] Encrypted storage + expiring view links (application-level encryption and 15-minute, user-bound signed links instead of provider presigned URLs, see [D14](./CLAUDE.md#d14-documents-encrypted-in-the-app-viewed-through-rightcar-signed-links-changed))
- [x] Built-in e-signature flow with audit trail
- [x] **Done when:** signed PDFs are generated, hashed, stored privately, and viewable through expiring links (126 tests total, plus a live smoke test through the real Celery worker, see `docs/BUILD_LOG.md`)

### 6. Maryland rules engine and checklist
- [x] `RuleSet`, `FeeRule`, `Requirement`, `ChecklistStep`, `BuyerChecklist` models (a missing source is refused by the database itself)
- [x] `fixtures/maryland_v1.json` with sources and effective dates (18 rules, each with an official source, a quote, and a date checked, see [`docs/maryland/sources.md`](./docs/maryland/sources.md))
- [x] Interview flow (`interview.py`)
- [x] **Done when:** a buyer's answers produce the right steps, and every rule has a source (187 tests total, plus a live run against a real closed deal, see `docs/BUILD_LOG.md`)

### 7. Frontend flows
- [x] Auth with passkeys (+ TOTP fallback) (verified on real phones in the two-phone runs on 2026-09-28 and 2026-09-29)
- [x] Deal screens (verify, terms, fund, handoff, release)
- [x] Responsive dialog pattern (Dialog on desktop, Drawer on mobile)
- [x] State-aware polling
- [x] Generated API types (`make types`)
- [x] PWA setup (manifest, service worker, install prompt) (verified in Chrome and on real phones)
- [x] **Done when:** two people on two phones can complete a mock deal, and each screen updates within a few seconds of the other (passed twice, 2026-09-28 and 2026-09-29, see `docs/BUILD_LOG.md`)

### 8. AI assistant
- [x] Context builder (`context.py`, with our own explanations in `knowledge.py`; no names or contact details are ever sent)
- [x] Versioned system prompts (`prompts/v1.md`)
- [x] Guardrails (reject invented amounts/rules) (amounts and percentages must be in the context, citations must exist, no "guarantee"; tested with deliberately bad mock replies)
- [x] Mock client and real (Anthropic API) client (live check against the API passed, see `docs/BUILD_LOG.md`)
- [x] **Done when:** the assistant answers only from context and refuses to invent amounts or rules (the owner tested it on the API page and on a phone and signed off on 2026-09-29, see `docs/BUILD_LOG.md`)

### 9. Ops tools
- [x] Admin views for flagged / stuck / disputed deals
- [x] Safe admin actions (always through `transition()`)
- [x] Runbooks in `docs/runbooks/`
- [x] **Done when:** every "something went wrong" scenario has an admin path and a runbook (owner's ops test passed twice on 2026-10-08, and the two open decisions are made and built, D18 and D19, see `docs/BUILD_LOG.md`)

### 10. Portfolio deploy
- [ ] Deployed to Render with mocks on (documents on Cloudflare R2, mock assistant, free subdomain)
- [ ] Clear "demo mode, no real money" banner
- [ ] **Done when:** a public demo runs end to end

---

## Open items before launch

These require the owner's action, not code. Checked off here as they're resolved; full detail behind each one lives in [section 18 of `CLAUDE.md`](./CLAUDE.md#18-open-items-and-things-to-verify).

**Business and legal**
- [ ] Attorney consult on the full flow (licensing, title verification claims, sign-after-fund ordering)
- [ ] Confirm whether a Title Service Agent license is needed for v2 MVA filing
- [ ] Choose an escrow partner (ACH for $30k+, weekend availability, API + webhooks, vehicle transactions)
- [ ] Decide how the escrow partner's own fee is handled (absorbed vs. passed through)
- [ ] Verify Persona's startup program terms
- [ ] Decide per-state timeout durations for auto-expiring unresponsive deals
- [ ] Confirm the e-signature consent wording satisfies the E-SIGN Act and Maryland law
- [ ] Print each party's verified legal name on documents (needs the identity provider's name stored)
- [x] Decide what happens when the buyer has the car and won't release (a 48-hour inspection window, then automatic release, CLAUDE.md D18)
- [ ] Confirm with the attorney that an automatic release disclosed in the terms is fine in Maryland, and that 48 hours is the right length
- [ ] Ask the attorney how a sale is undone when the car goes back after the handoff (the title is already signed over)
- [ ] Confirm the escalation path when the buyer neither releases nor returns the car (escrow partner's dispute process, arbitration as the fallback)
- [x] Decide what happens to a deal when a party fails the identity check (3 tries, then cancel, CLAUDE.md D19)
- [ ] Decide what a person whose identity check was declined can do next (other deals, support review)

**Maryland facts to verify against official sources**

Checked items were sourced from official MVA, Maryland General Assembly, or eCFR pages on 2026-09-24 (see [`docs/maryland/sources.md`](./docs/maryland/sources.md)). Each rule is still marked `sourced`, not `reviewed`, until a person checks it in admin.

- [x] Vehicle titling (excise) tax rate and calculation for private sales
- [x] Title fee and registration fees by vehicle class (registration term still `TODO(verify)`)
- [x] Maryland State Inspection requirements for a used car bought privately
- [x] Emissions (VEIP) requirements by county
- [x] What happens to plates in a private sale
- [ ] What a seller should do on sale day to limit liability (partly: remove and return plates)
- [x] Required contents of a Maryland bill of sale and which MVA forms apply
- [x] Odometer disclosure requirements and exemptions for older vehicles (federal; whether Maryland adds its own form is still open)
- [x] How a buyer can legally drive the car home after a private sale
- [ ] Review every `sourced` Maryland rule against its source in admin and mark it `reviewed`

---

## Repo layout

```
rightcar/
├── CLAUDE.md          # Source of truth: decisions, architecture, rules
├── README.md          # This file
├── docs/
│   └── BUILD_LOG.md   # Dated log of changes and errors, updated every session
├── backend/           # Django + DRF, Celery, Postgres
│   └── apps/
│       ├── core/          # Money helpers, encryption, idempotency, base models
│       ├── accounts/      # Users, roles, passkeys, step-up auth
│       ├── deals/         # State machine, the heart of the app
│       ├── payments/      # Escrow and the double-entry ledger
│       ├── documents/     # Bill of sale, odometer disclosure, signing
│       ├── mva_guide/     # Maryland rules engine and buyer checklist
│       ├── assistant/     # AI explanation layer
│       ├── identity/      # Identity verification
│       ├── vehicles/      # VIN decode and title checks
│       ├── integrations/  # Outbox and inbound webhooks
│       ├── notifications/ # SMS, email, in-app messages
│       └── ops/           # Internal ops tools
└── frontend/           # Next.js (App Router) + TypeScript, Tailwind, shadcn/ui
```

Full repo map with every file's purpose is in [section 12 of `CLAUDE.md`](./CLAUDE.md#12-repo-map). A "where do I go to change X" quick reference is in [section 13](./CLAUDE.md#13-where-do-i-go-to-quick-reference).

---

## Getting started

### Prerequisites

- Docker and Docker Compose
- Make
- Node.js (for local frontend tooling outside the container, e.g. editor tooling)
- Git

### First run

```bash
git clone https://github.com/butlerboy94/RightCar.git
cd RightCar
cp .env.example .env

make up          # start Postgres, Redis, Django, Celery, Next.js
make migrate      # run Django migrations
make superuser    # create a Django admin user
make seed         # load the Maryland rules fixture and demo data
```

Then open:

- **Frontend:** [http://localhost:3000](http://localhost:3000)
- **Django admin:** [http://localhost:8000/admin](http://localhost:8000/admin)

To try a deal on real phones (passkeys need HTTPS), follow [docs/runbooks/phone-testing.md](./docs/runbooks/phone-testing.md).

### Commands

| Command | What it does |
|---|---|
| `make up` | Start all services |
| `make down` | Stop all services |
| `make migrate` | Run Django migrations |
| `make superuser` | Create a Django admin user |
| `make seed` | Load Maryland rules fixture and demo data |
| `make test` | Run backend and frontend tests |
| `make lint` | Run ruff, mypy, ESLint, and TypeScript checks |
| `make types` | Regenerate the OpenAPI schema and frontend types |
| `make shell` | Open a Django shell |
| `make logs` | Follow logs for all services |

Environment variables are listed in `.env.example` and documented in [section 14 of `CLAUDE.md`](./CLAUDE.md#14-environment-variables).

---

## Working rules

A few rules that apply to every change, kept short here, in full in [section 17 of `CLAUDE.md`](./CLAUDE.md#17-working-rules-for-claude-code-and-developers):

- Never change deal state outside `transition()`.
- Never update or delete `DealEvent` rows.
- Never use floats for money, anywhere.
- Never call an external service inside a request handler or inside `transition()`. Use the outbox.
- Never hardcode fees, taxes, or Maryland rules.
- Never import a specific provider from business logic. Use the adapter factory.
- Never store ID images, SSNs, or bank account numbers.
- Tests are required for every state transition, guard, ledger posting, and money endpoint.
- No em dashes in any text, code comments, docs, commit messages, or UI copy.
- Update `CLAUDE.md` in the same PR as any architectural change.
- Keep `CLAUDE.md`, this README's progress tracker, and `docs/BUILD_LOG.md` up to date continuously, not just at milestones. See [section 20 of `CLAUDE.md`](./CLAUDE.md#20-build-log-and-change-tracking).

---

## License

Copyright 2026 Kaleb Butler. All rights reserved.

This is proprietary, closed-source software. No license is granted to use, copy, modify, or distribute it. See [`LICENSE`](./LICENSE) for the full terms.
