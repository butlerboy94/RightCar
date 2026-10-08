# Runbooks

Step-by-step guides for when something goes wrong with a deal. Every case has a place in Django admin to see it and a safe way to act on it (CLAUDE.md section 16, build step 9).

## Where to start

Open **Admin > Ops > Deals (ops queue)** (`/admin/ops/opsdeal/`) and filter by **Needs attention: Any reason**. Each deal lists why it's there. Work the queue top to bottom, in this order:

| What went wrong | Where you see it | Runbook |
|---|---|---|
| Money doesn't reconcile | Queue filter "Money doesn't reconcile", and **Payments > Reconciliation issues** | [reconciliation.md](./reconciliation.md) |
| Someone reported a problem after paying | Queue filter "Disputed" | [dispute.md](./dispute.md) |
| The inspection window ended but nothing was released | Queue filter "Automatic release overdue" | [failed-integration.md](./failed-integration.md) |
| Escrow hasn't confirmed a request | Queue filter "Waiting on escrow too long" | [failed-integration.md](./failed-integration.md) |
| A background step failed (outbox message or webhook) | Queue filter "A background step failed", **Integrations > Outbox messages** (status: failed), **Integrations > Inbound webhooks** (status: failed to process) | [failed-integration.md](./failed-integration.md) |
| The car failed the vehicle check | Queue filter "Vehicle check failed" | [flagged-vehicle.md](./flagged-vehicle.md) |
| A deal stopped moving | Queue filter "No progress in 3+ days" | [stuck-deal.md](./stuck-deal.md) |
| Someone asks why a deal was cancelled after an ID check | Not in the queue, nothing to fix. The `deal_cancelled` event says so | [identity-check.md](./identity-check.md) |

## Rules for every runbook

- **Every action needs a note.** The ops buttons ask for one, and it's saved on the deal's event log with your name. Write what you found and why you're acting, for whoever reads it next.
- **Nothing is edited by hand.** Deals, events, ledger entries, and documents are read-only in admin. Every change goes through an ops button, which goes through the same rules the app uses.
- **Ops never releases money to the seller.** The buyer does, with their own passkey or code, or it happens on its own when the inspection window ends with no problem reported. Ops can ask escrow to return the buyer's money (a refund), but only before the car changed hands. After that, a refund only follows the seller confirming the car is back. See [dispute.md](./dispute.md).
- **When it's a legal question, stop.** Don't give legal advice. Write a note and escalate to the owner.

## Giving someone ops access

A superuser does this once per person, in **Admin > Accounts > Users**:

1. Add a user with their email, name, and a password.
2. On their page, tick **Staff status**, add them to the **Ops** group, and save. Leave **Superuser status** off.

The Ops group can read every deal, event, document, ledger entry, escrow request, outbox message, and webhook. It can use the ops buttons: add a note, open a dispute, refund the buyer, cancel or expire a deal that isn't funded, retry a failed outbox message, re-run a failed webhook, run reconciliation, and resolve a reconciliation issue. It can't edit any record or see user accounts. Django admin's **History** link on each record shows who pressed which button.

## Developer runbooks

- [Testing a mock deal on two phones](./phone-testing.md): an HTTPS tunnel so passkeys work on real phones (build step 7's definition of done).
