# Someone reported a problem after paying

**You see it:** the ops queue (`/admin/ops/opsdeal/`) with the filter **Disputed**. The reason is shown as "Disputed: ...".

A dispute holds the buyer's money in escrow and stops the deal until you settle it. Only a funded deal can be disputed: `funded`, `documents_signed`, or `handoff_confirmed`. Before funding there's no money to hold, so the deal can simply be cancelled.

## Opening one

Usually a party opens it in the app ("Report a problem"). If someone tells support instead, open it for them: select the deal, choose **Open a dispute (holds the money)**, and write what they told you.

## 1. Gather the facts

On the deal's page (`/admin/ops/opsdeal/<id>/`):

- **Event log:** who did what and when, including any earlier notes.
- **Escrow requests:** what was asked of the escrow partner and whether it confirmed.
- **Documents:** open them under **Documents > Documents**, searching by the deal id. Each document page has fresh 15-minute view links for the unsigned and signed PDFs.

Then contact both parties. Write a note for every call or email (**Add a note**).

## 2. Settle it

There are two endings. Which one depends on where the deal was when the dispute was opened. The last `deal_disputed` event shows the state it came from.

### The buyer gets their money back (refund)

Use this when the car didn't change hands, the seller didn't show, or both agree to undo the sale.

1. Select the deal and choose **Refund the buyer**. The confirmation page shows the amount. Write why.
2. RightCar asks the escrow partner to return the money. The deal moves to `refunded` when escrow confirms, usually right away in the demo.
3. No fees are charged to either side.

Refund the buyer is also how an abandoned, funded deal ends (see [stuck-deal.md](./stuck-deal.md)). From `funded` you can refund without opening a dispute first. From `documents_signed` or `handoff_confirmed` you have to open a dispute first, so the event log shows why money went back after documents were signed.

### The seller gets paid (the buyer releases)

This is only possible when the dispute was opened **after both parties confirmed the handoff** (from `handoff_confirmed`). The car, keys, and signed documents already changed hands.

1. Tell the buyer what you found. If they agree the sale should go through, they open the deal in the app. The **Release the funds** button is back for them.
2. They release with their passkey or code, and the deal closes on its own.
3. Write a note with what was agreed.

**Ops can never release the money for the buyer.** Releasing always takes the buyer's own step, with step-up authentication (CLAUDE.md guiding principle: the customer is in control).

## When it doesn't fit

- **A dispute opened before the handoff, and both still want the sale.** A disputed deal can't go back to `funded`. Refund the buyer and have them start a new deal.
- **The buyer won't release, but the seller says they're owed.** RightCar can't decide this or force a release. Write a note and escalate to the owner. What happens next (the escrow partner's own dispute process, mediation) is an open question for the attorney and the escrow partner (CLAUDE.md section 18).
- **Anything that sounds like a legal claim** (fraud, a hidden defect, a threatened lawsuit): don't advise. Note it and escalate to the owner.
