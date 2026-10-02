# Money doesn't reconcile

**You see it:** **Payments > Reconciliation issues** (`/admin/payments/reconciliationissue/`), filtered to **Open**. Each issue's deal also shows up in the ops queue under **Money doesn't reconcile**.

Reconciliation runs every morning at 6:00 (Celery beat), and whenever you press **Run reconciliation now** on the issues page. It compares RightCar's own money records with each other (CLAUDE.md section 7 rule 7) and records anything that doesn't add up. It never fixes anything itself. The same problem found again tomorrow updates **Last seen** on the open issue rather than adding a new one.

Comparing against the escrow partner's own records isn't possible yet. It waits on a real escrow partner (CLAUDE.md section 18).

**These come first.** A money problem outranks everything else in the queue.

## The four kinds

### The ledger as a whole doesn't sum to zero

Every posting is balanced by design, so this means a ledger row was written outside `ledger.post_transaction()`, by a script or by hand. Stop and escalate to a developer. Don't post anything to "fix" it until you know which rows are wrong.

### Escrow balance doesn't match the deal's state

The issue shows the expected and actual `escrow_held` and `seller_payable` balances. Money should be held from `funded` until the deal closes or is refunded, and be zero before and after.

Look at the deal's postings under **Payments > Ledger transactions** (search by deal id), and compare them with the event log: which posting is missing, extra, or for the wrong amount? Escalate to a developer with what you found.

Ledger rows are never edited or deleted. A correction is a new, balanced posting that reverses the wrong one, made by a developer with `ledger.post_transaction()`. It should be checked by a second person, with the issue id in its description.

### Escrow hasn't confirmed a request

A funding, release, or refund request has waited over an hour. Follow "Escrow hasn't confirmed a request" in [failed-integration.md](./failed-integration.md).

### Escrow confirmed, but the deal didn't move

The escrow partner says the money moved, but the deal didn't follow. This is the most serious kind: the money and the app disagree.

1. Find the deal's webhook under **Integrations > Inbound webhooks** (status: failed to process) and read the error.
2. A temporary error: re-run the webhook ([failed-integration.md](./failed-integration.md)). The deal moves on.
3. A guard refused it. For example "Funded amount ... does not match the agreed total" means the buyer paid a different amount than they agreed to. Don't re-run it. Contact the escrow partner and the buyer. The usual fix is a refund, then a new deal ([dispute.md](./dispute.md)).

## Closing an issue

Once you know why the numbers differed and the cause is fixed, select the issue and choose **Mark resolved**, with a note saying what you found and did. The note is also added to the deal's event log. Run reconciliation again to confirm nothing new turns up.

Resolve an issue only when you understand it, even if it seems to have fixed itself. A money difference that went away on its own still needs someone to know why.
