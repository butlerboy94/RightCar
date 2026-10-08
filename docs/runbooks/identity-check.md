# An identity check didn't pass

**You see it:** a cancelled deal whose `deal_cancelled` event says "The buyer's (or seller's) identity check was declined" or "needed another try too many times". The checks themselves are under **Identity > Verification requests**, searching by the deal's party.

There's nothing to fix. This runbook is for when someone contacts support about it.

## How it works (CLAUDE.md D19)

- The provider answers each check one of three ways: **approved**, **needs another try** (a blurry photo, glare, a session that timed out), or **declined**.
- After "needs another try", the person can run the check again from the deal, up to 3 checks per person per deal (`IDENTITY_MAX_ATTEMPTS`).
- A decline, or the last try failing, cancels the deal on its own. Identity checks happen before funding, so no money moved and nobody is charged a fee.
- The other person only sees that the deal was cancelled, never why.

## When someone contacts support

- **Never tell either person why the other one's check didn't pass**, and don't confirm that it was an identity problem to the other side.
- **The person whose check failed** can be told it didn't pass. RightCar stores only the result, never their ID images, so we can't say what the provider saw. If they think it's a mistake, write a note and escalate to the owner.
- **Both still want the sale:** they start a new deal, which gives fresh tries. What a person whose check was declined can do next (whether they can start new deals at all) isn't decided yet (CLAUDE.md section 18), so escalate that case to the owner.

## Trying it in the demo

The mock identity check passes for everyone, unless the email address has `+idretry` (every check asks for another try) or `+iddecline` (every check is declined), for example `you+idretry@example.com`.
