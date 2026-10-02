# The car failed the vehicle check

**You see it:** the ops queue (`/admin/ops/opsdeal/`) with the filter **Vehicle check failed**. The reason says what failed, for example "Vehicle check failed: has a lien".

The deal is stuck at `parties_verified`. Both people passed their identity checks, but the vehicle check found something v1 can't handle. The same deal usually also shows a failed `vehicles.verify` outbox message, because the check itself is what refused it.

## What each failure means

| Reason | Why the deal can't continue |
|---|---|
| title check didn't pass | The title history check (NMVTIS) found a problem, such as a salvage brand or a reported theft |
| has a lien | A lender still has a claim on the car. v1 doesn't handle loan payoffs (CLAUDE.md D4) |
| not a Maryland title | v1 is Maryland only |
| seller's name doesn't match their ID | The name on the title isn't the seller's verified name |

There's no override. These are the rules for what RightCar can safely handle (CLAUDE.md section 6.3), and the check exists to stop exactly these sales.

## Act

1. Look at the details under **Vehicles > Vehicles**: search the deal's VIN, and the title check result is on the car's page.
2. Contact the seller:
   - **Lien:** the seller pays off the loan and gets a clear title from the lender, then starts a new deal.
   - **Name mismatch:** often a spelling difference or a car titled under another family member's name. The person named on the title has to be the seller. If the check got the name wrong, see "If you think the check was wrong" below.
   - **Not a Maryland title / failed title check:** RightCar can't help with this car in v1.
3. Tell the buyer. Never share title history details beyond what the buyer can already see in the app.
4. Select the deal and choose **Cancel (only before funding)**, with a note on what failed and what you told them. No fees are charged.

## If you think the check was wrong

If the title provider corrects its record, the check can be run again. Retry the deal's failed `vehicles.verify` outbox message (see [failed-integration.md](./failed-integration.md)). If it passes this time, the deal moves on by itself. In the demo, the mock title check always passes, so you won't see this there.
