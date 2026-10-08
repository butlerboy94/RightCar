# What RightCar itself says about its own process: what each deal state,
# action, and document means. This is the assistant's only source for
# "how does RightCar work" questions (CLAUDE.md section 9), so it stays
# about our workflow and never states a law. Maryland rules come from the
# rules engine (apps.mva_guide), never from here.
#
# The state descriptions mirror frontend/lib/deal-states.ts. Adding a
# state means updating both (CLAUDE.md section 6.4), and
# tests/test_context.py fails if a state is missing here.
from apps.deals.api import actions
from apps.deals.models import OdometerStatus
from apps.deals.states import DealState
from apps.documents.models import DocumentKind

STATE_EXPLANATIONS: dict[str, str] = {
    DealState.CREATED: "One party started the deal with a VIN and asking price, and the other party hasn't joined yet.",
    DealState.INVITED: "The other party has been sent an invite link and hasn't finished joining and verifying yet.",
    DealState.PARTIES_VERIFIED: "Both the buyer's and the seller's identities are verified. Next, the vehicle is checked.",
    DealState.VEHICLE_VERIFIED: (
        "The VIN is decoded, the title history check passed, and the seller confirmed they have the "
        "Maryland title in hand with no lien. Next, both parties agree on the price and terms."
    ),
    DealState.TERMS_AGREED: "Both parties accepted the same price and terms. Next, the buyer funds escrow.",
    DealState.FUNDED: (
        "The escrow partner confirmed the buyer's money is held. It stays there until the buyer releases "
        "it. Next, at the handoff, the seller records the mileage and both parties sign the documents."
    ),
    DealState.DOCUMENTS_SIGNED: (
        "Both parties signed the bill of sale and the odometer disclosure. Next, both confirm the car and "
        "keys changed hands."
    ),
    DealState.HANDOFF_CONFIRMED: (
        "Both parties confirmed the handoff, and the inspection window is running. The buyer can release the "
        "money to the seller now, or report a problem with the title, VIN, or mileage before the window ends. "
        "If the buyer does neither, escrow releases the money to the seller automatically when the window ends."
    ),
    DealState.FUNDS_RELEASED: (
        "Escrow confirmed the release, either because the buyer approved it or because the inspection window "
        "ended with no problem reported. The deal closes automatically a moment later."
    ),
    DealState.CLOSED: (
        "The deal is complete and the fees were collected. The buyer can now follow the Maryland titling "
        "and registration checklist."
    ),
    DealState.CANCELLED: "The deal was cancelled before any money was funded. No fees were charged.",
    DealState.EXPIRED: "The deal expired because it didn't move forward in time. No fees were charged.",
    DealState.DISPUTED: (
        "A problem was raised after funding. The money stays held in escrow while RightCar's team reviews it. "
        "If it was raised after the car changed hands, it ends one of two ways: the buyer releases the money "
        "after all, or the buyer returns the car, keys, and title, the seller confirms it, and escrow returns "
        "the buyer's money."
    ),
    DealState.REFUNDED: "Escrow returned the buyer's money. No fees were charged.",
}

ACTION_EXPLANATIONS: dict[str, str] = {
    actions.INVITE: "Create an invite link and send it to the other person so they can join the deal.",
    actions.VERIFY_IDENTITY: "Verify your identity. Both people in a deal have to be verified before it can move forward.",
    actions.PROPOSE_TERMS: "Propose the price and handoff details. The other person then accepts or proposes different terms.",
    actions.ACCEPT_TERMS: "Accept the terms the other person proposed. Once both of you accept the same version, the terms are locked.",
    actions.FUND: (
        "Send the agreed total to the escrow partner. You'll confirm it's you with a passkey or authenticator "
        "code first. The money is held, not paid to the seller, until you release it."
    ),
    actions.RECORD_ODOMETER: "At the handoff, record the car's mileage. It's printed on the odometer disclosure.",
    actions.SIGN_DOCUMENTS: "Read and sign the bill of sale and the odometer disclosure.",
    actions.CONFIRM_HANDOFF: "Confirm that the car and keys changed hands.",
    actions.APPROVE_RELEASE: (
        "Release the money held in escrow to the seller. You'll confirm it's you with a passkey or "
        "authenticator code first. This can't be undone. If you don't, it releases automatically when the "
        "inspection window ends, unless you report a problem first."
    ),
    actions.CONFIRM_RETURN: (
        "Confirm the buyer gave back the car, keys, and title. Escrow then returns the buyer's money. You'll "
        "confirm it's you with a passkey or authenticator code first."
    ),
    actions.START_CHECKLIST: "Answer a few questions to get your personal Maryland titling and registration checklist.",
    actions.CANCEL: "Cancel the deal. This is only possible before the buyer funds escrow, and no fees are charged.",
    actions.DISPUTE: (
        "Report a problem. The money stays held in escrow while RightCar's team reviews it. After the handoff, "
        "only the buyer can, only before the inspection window ends, and only for a problem with the title, "
        "the VIN, or the mileage, because a private sale is as-is."
    ),
}

DOCUMENT_EXPLANATIONS: dict[str, str] = {
    DocumentKind.BILL_OF_SALE: (
        "A record of the sale between the buyer and the seller: the vehicle and its VIN, the sale price, "
        "the date of sale, and both parties' signatures. RightCar prepares it from the agreed terms, but "
        "the buyer and the seller are the parties to the sale, not RightCar."
    ),
    DocumentKind.ODOMETER_DISCLOSURE: (
        "The seller's written statement of the car's mileage at the handoff, and whether that reading is "
        "the actual mileage. Both parties sign it."
    ),
}

ODOMETER_STATUS_EXPLANATIONS: dict[str, str] = {
    OdometerStatus.ACTUAL: "The seller states the reading is the car's actual mileage.",
    OdometerStatus.EXCEEDS_MECHANICAL_LIMITS: (
        "The seller states the car has gone past what the odometer can display, so it has rolled over."
    ),
    OdometerStatus.NOT_ACTUAL: "The seller states the reading is not the actual mileage. Ask the seller why before signing.",
}

# Facts about RightCar's model that don't depend on any one deal. Every
# number here is filled in by context.py from our own code, never typed.
HOW_RIGHTCAR_WORKS = [
    "RightCar helps a buyer and a seller who already found each other complete a private car sale in Maryland.",
    "RightCar never owns the car and never holds the money. A licensed escrow partner holds the buyer's money until the buyer releases it, or until the inspection window after the handoff ends with no problem reported.",
    "The buyer and the seller each pay a flat RightCar fee, and only when the deal completes. There's no fee if the deal is cancelled, expires, or is refunded.",
    "Money actions (funding and releasing) always need the person to confirm it's them with a passkey or an authenticator code.",
    "RightCar checks the vehicle's title history and verifies both people's identities. These checks lower the risk, but they are not a promise about the car.",
    "After the deal closes, the buyer titles and registers the car at the Maryland MVA themselves, using RightCar's step-by-step checklist.",
    "v1 only handles cars in Maryland with the title in hand and no lien.",
]
