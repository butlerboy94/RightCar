# A deal stopped moving

**You see it:** the ops queue (`/admin/ops/opsdeal/`) with the filter **No progress in 3+ days**. The deal has had no event for three days and isn't finished.

A stale deal is only shown to you. Nothing changes it automatically: how long each state may sit before a deal expires on its own is still an open decision (CLAUDE.md section 18).

## 1. Check it isn't a different problem

Open the deal. If **Needs attention because** lists anything besides "No progress", handle that first. Its runbook comes before this one:

- a failed background step or escrow waiting: [failed-integration.md](./failed-integration.md)
- vehicle check failed: [flagged-vehicle.md](./flagged-vehicle.md)
- open reconciliation issue: [reconciliation.md](./reconciliation.md)

## 2. Find out who it's waiting on

Read the state and the **event log** at the bottom of the deal page.

| State | Waiting on |
|---|---|
| `created` | The creator to send the invite link, or their identity check |
| `invited` | The other person to open the link and join, then both identity checks |
| `parties_verified` | The vehicle check. It runs on its own in seconds, so a deal sitting here usually failed it (see step 1) |
| `vehicle_verified` | Someone to propose terms, then both to accept the same version |
| `terms_agreed` | The buyer to fund escrow |
| `funded` | The handoff: the seller records the odometer, then both sign both documents |
| `documents_signed` | Both to confirm the car and keys changed hands |
| `handoff_confirmed` | The buyer to release the funds |
| `funds_released` | Nobody: the deal closes on its own (the `deals.close` outbox message). Stuck here means that message failed, see [failed-integration.md](./failed-integration.md) |

## 3. Act

1. Contact the person it's waiting on (RightCar doesn't send reminders yet).
2. Record what happened with **Add a note** (select the deal, choose the action, press Go). For example: "Called the buyer 10/2, funding Monday."
3. If both people have walked away:
   - **Before funding** (`created` through `terms_agreed`): use **Mark expired** if nobody answers, or **Cancel** if they told you they're done. Neither charges a fee.
   - **After funding**, the buyer's money is in escrow and the deal can't simply end. Use **Open a dispute** with a note that the deal was abandoned, then follow [dispute.md](./dispute.md) to refund the buyer.

## What you can't do

- You can't move a deal forward for someone. Every step is the customer's own action.
- You can't edit a deal's details. If a party typed something wrong in the terms, they propose new terms themselves before both accept.
