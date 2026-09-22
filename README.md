# RightCar

RightCar is a Maryland-first platform that makes private party car sales (person to person) safe, transparent, and simple.

Buyers and sellers who already found each other anywhere (Facebook Marketplace, Craigslist, word of mouth) bring their deal into RightCar. RightCar verifies both people, checks the vehicle's title history, generates and collects signatures on the required documents, holds the buyer's money through a licensed escrow partner until the handoff, releases funds to the seller, and then walks the buyer step by step through titling and registering the car in Maryland.

RightCar is a **pure facilitator**. It never owns the car and never holds the money itself, a licensed escrow partner does that. The buyer and seller remain the legal parties to the sale.

**Long-term vision (not v1):** an AI-powered marketplace for dealer and private party cars, new and used, that handles the entire process from finding a car to getting it in the driveway, with dealers paying a flat monthly subscription.

For the full picture of how this project is organized and why, see [`CLAUDE.md`](./CLAUDE.md), the single source of truth for this codebase. It covers the decision log, the tech stack, the deal state machine, money rules, security rules, AI assistant rules, the Maryland rules engine, the repo map, and the build order. Read it before making any architectural change.

## Guiding principles

- **The customer is in control.** Nothing is submitted, signed, funded, or released without the customer's explicit action.
- **Every number is explained.** Any price, fee, or amount can be traced back to where it came from.
- **Every document is explained** in plain language before signing.
- **The AI shows its work** and cites its sources.
- **No surprises.** The fee is shown up front. Agreed terms must match the documents.
- **Educate, don't steer.** We lay out options. The customer decides.

## What v1 covers

- Maryland only, private party sales only
- Sellers who have the title in hand with no liens
- Buyers paying cash or using outside pre-approved financing
- Identity verification for both parties
- VIN decode (NHTSA vPIC) and title history check (NMVTIS-approved provider)
- Offers and final terms agreed in writing inside the app
- A licensed escrow partner holding the buyer's funds
- E-signed bill of sale and odometer disclosure at handoff
- Handoff confirmation by both parties, then funds released to the seller
- A TurboTax-style guided Maryland titling and registration checklist for the buyer
- An AI assistant that explains the process, documents, and fees using RightCar's own data only
- Internal ops tools for stuck, flagged, and disputed deals

See section 2 of `CLAUDE.md` for the full list of what v1 explicitly does **not** include (liens, RightCar-arranged financing, MVA filing on the buyer's behalf, dealer listings, other states, native apps).

## Business model

$99 from the buyer and $99 from the seller, collected only when the deal completes. No fee if the deal is cancelled or expires.

## Tech stack

| Layer | Choice |
|---|---|
| Backend | Python 3.12, Django + Django REST Framework |
| Database | PostgreSQL 16 |
| Background jobs | Celery + Redis |
| PDFs | WeasyPrint |
| Frontend | Next.js (App Router) + TypeScript, Tailwind CSS, shadcn/ui |
| Mobile | Progressive Web App (no native apps in v1) |
| Auth | Passkeys (WebAuthn) first, TOTP fallback |
| Infra | Docker Compose locally, containers in production |

Every outside service (identity, title history, escrow, e-signature, SMS, email, AI) sits behind an adapter with a mock and a real implementation, see D10 in `CLAUDE.md`.

## Status

This project is under active development, following the build order in section 16 of `CLAUDE.md`. It is currently a portfolio build running on mock adapters, no real money moves.

## Getting started

Local development uses Docker Compose and a Makefile (`make up`, `make migrate`, `make seed`, `make test`, `make lint`, `make types`). See section 15 of `CLAUDE.md` for the full command reference and section 14 for environment variables.
