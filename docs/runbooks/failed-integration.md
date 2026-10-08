# A background step failed, or escrow hasn't confirmed

RightCar talks to its partners (identity, title check, escrow) and does slower work (documents, closing a deal) in the background, never while someone waits on a screen (CLAUDE.md sections 5.3 and 5.4):

- **Outbox messages** are requests RightCar sends out, for example "ask escrow to release".
- **Inbound webhooks** are the partner's answers, for example "release done".

Both can be repeated safely. Every step checks what already happened before doing anything, so a retry never does something twice.

## A failed outbox message

**You see it:** the ops queue filter **A background step failed** ("Failed: kind (error)"), or **Integrations > Outbox messages** with **Status: Failed**.

1. Open the message and read **Last error**.
2. Fix the cause first, or the retry will fail the same way:
   - *A partner was down or timed out:* nothing to fix. Retry.
   - *The deal had already moved on* (for example a `vehicles.verify` failing with "Cannot move a deal from..."): the step isn't needed any more. Leave it, and add a note to the deal saying so.
   - *A guard refused it* (for example "The title history check has not passed"): this is a business rule, not a glitch. Find the runbook for that situation, such as [flagged-vehicle.md](./flagged-vehicle.md).
   - *A code error* (a Python exception): escalate to a developer with the message id.
3. Select the message and choose **Retry selected failed messages**. It goes back to pending and is sent right away.
4. If it fails again, the error is updated. Don't keep retrying the same error.

The `deals.close` message closes a deal after the money is released. If it fails, the deal stays at `funds_released`: the seller has been paid, but the ledger isn't settled and no fee is recorded yet. Retry it once the cause is fixed.

## A webhook that failed to process

**You see it:** **Integrations > Inbound webhooks** with **Status: Failed to process**.

1. Read the **Processing error** column.
2. Fix the cause the same way as above.
3. Select it and choose **Re-run selected webhooks that haven't been processed**. The message says how many went through and how many still fail.

A webhook that arrived twice is stored once and never shows as failed. That's expected (CLAUDE.md section 5.4).

## The inspection window ended but nothing was released

**You see it:** the ops queue filter **Automatic release overdue** ("The inspection window ended ... and nothing was released"). The buyer neither released nor reported a problem, the window ended more than an hour ago, and escrow still hasn't been asked to release (CLAUDE.md D18).

1. The release is asked for by a Celery beat task every 5 minutes (`release-due-deals` in `config/celery.py`). Check `celery_beat` and `celery_worker` are running (`docker compose ps` in local dev). If they weren't, start them and the next run picks the deal up on its own.
2. If they are running, look for "Automatic release failed" in the worker logs or Sentry for this deal id. Fix the cause, and the next run tries again.
3. Write a note with what you found.

Don't open a dispute just to make the queue entry go away. The buyer agreed to the automatic release in the terms, and holding the money now goes against them. If the buyer contacted support before the window ended, that's different: open the dispute and note when they got in touch.

## Escrow hasn't confirmed a request

**You see it:** the ops queue filter **Waiting on escrow too long** ("Escrow hasn't confirmed the funding since ..."). An escrow request has waited more than an hour.

1. On the deal page, check **Escrow requests** and **Outbox messages**.
2. If the matching outbox message (`escrow.create_funding_transaction`, `escrow.release_funds`, or `escrow.refund_funds`) is still **pending**, it was never sent. The Celery worker isn't running. In local dev, check `docker compose ps` shows `celery_worker` and `celery_beat` running (start them with `docker compose up -d celery_worker celery_beat`).
3. If it was **sent**, the partner hasn't answered. In the demo, the mock answers instantly, so this means its webhook failed (see above). With a real partner, look the request up in their dashboard by the **provider reference** on the escrow request. A wire can take a business day.
4. Write a note with what you found.

Never fund, release, or refund the same deal a second way while a request is pending. The ops refund button refuses on its own if a refund or release was already requested.
