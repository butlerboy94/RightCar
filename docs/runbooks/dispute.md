# Someone reported a problem after paying

**You see it:** the ops queue (`/admin/ops/opsdeal/`) with the filter **Disputed**. The reason is shown as "Disputed: ...".

A dispute holds the buyer's money in escrow and stops the deal until it's settled. Only a funded deal can be disputed: `funded`, `documents_signed`, or `handoff_confirmed`. Before funding there's no money to hold, so the deal can simply be cancelled. Once escrow has been asked to release the money (by the buyer, or because the inspection window ended), nobody can dispute it any more.

## Who can report a problem, and when (CLAUDE.md D18)

- **Before the handoff** (`funded`, `documents_signed`): either person, in their own words.
- **After both confirmed the handoff** (`handoff_confirmed`): only the buyer, only during the inspection window (48 hours unless the terms say otherwise), and only for one of three reasons: a problem with the title, a VIN that doesn't match the documents, or mileage that doesn't match the odometer disclosure. A private sale is as-is, so "I changed my mind" doesn't count. The reason shows on the `deal_disputed` event as `reason_code`.
- **If the buyer does nothing**, the money releases to the seller automatically when the window ends. Nobody in ops does anything for that.

If someone tells support instead of using the app, open it for them: select the deal, choose **Open a dispute (holds the money)**, and write what they told you. Opening one after the handoff stops the automatic release.

## 1. Gather the facts

On the deal's page (`/admin/ops/opsdeal/<id>/`):

- **Event log:** who did what and when, including any earlier notes.
- **Money and handoff:** when the inspection window ends (`release_due_at`), and whether the seller confirmed the car is back.
- **Escrow requests:** what was asked of the escrow partner and whether it confirmed.
- **Documents:** open them under **Documents > Documents**, searching by the deal id. Each document page has fresh 15-minute view links for the unsigned and signed PDFs.

Then contact both parties. Write a note for every call or email (**Add a note**).

## 2. Settle it

Which endings are possible depends on whether the car changed hands. The last `deal_disputed` event shows the state the deal came from.

### Before the handoff: refund the buyer

The car and documents never changed hands, so the only ending is a refund.

1. Select the deal and choose **Refund the buyer**. The confirmation page shows the amount. Write why.
2. RightCar asks the escrow partner to return the money. The deal moves to `refunded` when escrow confirms, usually right away in the demo.
3. No fees are charged to either side.

Refund the buyer is also how an abandoned, funded deal ends (see [stuck-deal.md](./stuck-deal.md)). From `funded` you can refund without opening a dispute first. From `documents_signed` you have to open a dispute first, so the event log shows why money went back after documents were signed.

### After the handoff: the buyer releases, or the car goes back

The buyer has the car, keys, and signed title. **Ops can't refund here, and can't release.** The two endings are both in the app:

- **The sale goes through.** If the buyer agrees the problem is sorted out, they open the deal and tap **Release the funds** (it's back for them), with their passkey or code. The deal closes on its own.
- **The sale is undone.** The buyer returns the car, every key, and the title to the seller. The seller opens the deal and taps **Confirm the car is back**, with their passkey or code. That asks escrow to return the buyer's money, and the deal moves to `refunded`. No fees.

The buyer never gets the money back while keeping the car: the state machine refuses a refund after the handoff until the seller has confirmed the return (`guard_refunded`).

Your job is to help them get to one of those two, and to write a note with what was agreed.

## When it doesn't fit

- **A dispute opened before the handoff, and both still want the sale.** A disputed deal can't go back to `funded`. Refund the buyer and have them start a new deal.
- **The car went back, but it's not in the shape it left in, or the title was signed over at the MVA already.** Don't press anything. Undoing a signed title is real paperwork, and how it's done is an open question for the attorney (CLAUDE.md section 18). Note it and escalate to the owner.
- **After the handoff, the buyer neither releases nor returns the car.** The money stays in escrow. RightCar can't decide it. Write a note and escalate to the owner. The intended path is the escrow partner's own dispute process, with outside arbitration as the fallback, both still to be confirmed with the attorney and the chosen escrow partner (CLAUDE.md section 18).
- **Anything that sounds like a legal claim** (fraud, a hidden defect, a threatened lawsuit): don't advise. Note it and escalate to the owner.
