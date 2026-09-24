# The handoff paperwork, end to end (CLAUDE.md section 6.3, "to
# documents_signed", and D12: documents are signed at the handoff, after
# funding, once the odometer is recorded).
#
#   1. apps.deals.services.record_odometer() calls
#      request_handoff_documents(), which queues generation through the
#      outbox. Rendering is local, but writing to object storage is an
#      external call, so it never happens inside a request handler
#      (CLAUDE.md section 5.3, section 17 rule 8).
#   2. handle_outbox_generate_handoff_documents() renders both PDFs,
#      hashes them, encrypts and stores them, and records a Document row
#      for each.
#   3. Each party calls sign_document() once per document, passing the
#      fingerprint (content_sha256) of the version they were shown. Only
#      database writes happen here, so it is safe to call from a request
#      handler. The last signature queues finalization.
#   4. handle_outbox_finalize_documents() has the e-signature adapter
#      produce each signed PDF (signatures plus audit certificate),
#      stores it, and then moves the deal to documents_signed through
#      apps.deals.services.complete_document_signing() (which calls
#      transition(), CLAUDE.md section 5.1).
import uuid

from django.db import transaction as db_transaction
from django.utils import timezone

from apps.core.demo import is_demo_mode
from apps.core.money import format_cents
from apps.deals.models import Deal, DealEvent, DealRole
from apps.deals.states import DealState
from apps.integrations.models import OutboxMessage
from apps.integrations.outbox import enqueue
from apps.vehicles.models import Vehicle

from . import render, storage
from .adapters import get_esign_adapter
from .formatting import format_date, format_miles
from .models import REQUIRED_HANDOFF_DOCUMENTS, Document, DocumentKind, DocumentStatus, Signature

# What every signer agrees to by typing their name. Stored verbatim on
# each Signature, so changing this text later never changes what someone
# already agreed to.
# TODO(verify): whether this consent satisfies the federal E-SIGN Act and
# Maryland's electronic transactions law for consumer signatures (for
# example, whether a separate consent to do business electronically is
# required first). Tracked in CLAUDE.md section 18.
CONSENT_TEXT = (
    "I have reviewed this exact version of the document. By typing my name and tapping Sign, "
    "I agree to sign it electronically, and I understand my electronic signature has the same "
    "effect as signing on paper."
)

# Both parties sign every handoff document: the seller as transferor, the
# buyer as transferee (the odometer disclosure needs both, the bill of
# sale records both sides of the sale).
REQUIRED_SIGNER_ROLES: tuple[str, ...] = (DealRole.SELLER, DealRole.BUYER)

_DOCUMENT_TITLES: dict[str, str] = {
    DocumentKind.BILL_OF_SALE: "Bill of sale",
    DocumentKind.ODOMETER_DISCLOSURE: "Odometer disclosure statement",
}


class DocumentError(Exception):
    """A document action isn't allowed right now (wrong deal state, stale
    fingerprint, already signed, and so on). The message is written for
    the person who tried it."""


# --- Queries ---


def current_document(deal: Deal, kind: str) -> Document | None:
    """The latest version of one kind of document that hasn't been
    superseded, or None if none has been generated yet."""
    return (
        Document.objects.filter(deal=deal, kind=kind)
        .exclude(status=DocumentStatus.SUPERSEDED)
        .order_by("-version")
        .first()
    )


def current_documents(deal: Deal) -> list[Document]:
    docs = [current_document(deal, kind) for kind in REQUIRED_HANDOFF_DOCUMENTS]
    return [doc for doc in docs if doc is not None]


def deal_has_any_signatures(deal: Deal) -> bool:
    """Once anyone has signed, the paperwork (and so the odometer
    reading on it) is locked. Changing it after that would mean
    invalidating a signature, which needs a human (ops), not an API
    call."""
    return Signature.objects.filter(document__deal=deal).exclude(
        document__status=DocumentStatus.SUPERSEDED
    ).exists()


def all_documents_fully_signed(deal: Deal) -> bool:
    """True once every required document has a stored signed PDF and a
    matching signature from both parties. The same check
    apps.deals.guards.guard_documents_signed makes, in one place."""
    for kind in REQUIRED_HANDOFF_DOCUMENTS:
        doc = current_document(deal, kind)
        if doc is None or doc.status != DocumentStatus.SIGNED or not doc.signed_sha256:
            return False
        if not _has_all_signatures(doc):
            return False
    return True


def _has_all_signatures(document: Document) -> bool:
    roles = set(
        document.signatures.filter(document_sha256=document.content_sha256).values_list(
            "role", flat=True
        )
    )
    return roles >= set(REQUIRED_SIGNER_ROLES)


# --- Step 1 and 2: generation ---


def request_handoff_documents(*, deal: Deal) -> OutboxMessage:
    """Queues generation of the bill of sale and odometer disclosure.
    Called by apps.deals.services.record_odometer()."""
    return enqueue(deal=deal, kind="documents.generate_handoff", payload={"deal_id": str(deal.id)})


def build_document_data(deal: Deal, kind: str) -> dict:
    """The structured values a document is rendered from. Everything
    comes from records both parties already confirmed: the locked terms
    version (price, CLAUDE.md section 7 rule 6), the decoded vehicle,
    and the odometer recorded at the handoff. JSON-serializable, since
    it is stored (encrypted) on the Document."""
    terms = deal.terms_versions.first()  # DealTerms.Meta.ordering is -version
    if terms is None:
        raise DocumentError("Documents can't be prepared before terms are agreed.")
    if deal.odometer_reading_miles is None:
        raise DocumentError("Record the odometer reading before preparing documents.")
    vehicle = Vehicle.objects.filter(deal=deal).first()
    sale_date = timezone.localdate()
    return {
        "kind": kind,
        "title": _DOCUMENT_TITLES[kind],
        "deal_id": str(deal.id),
        "terms_version": terms.version,
        "sale_date": sale_date.isoformat(),
        "sale_date_display": format_date(sale_date),
        "price_cents": terms.price_cents,
        "price_display": format_cents(terms.price_cents),
        "seller_name": _party_display_name(deal, DealRole.SELLER),
        "buyer_name": _party_display_name(deal, DealRole.BUYER),
        "vin": deal.vin,
        "vehicle_year": vehicle.year if vehicle else None,
        "vehicle_make": vehicle.make if vehicle else "",
        "vehicle_model": vehicle.model if vehicle else "",
        "odometer_miles": deal.odometer_reading_miles,
        "odometer_display": format_miles(deal.odometer_reading_miles),
        "odometer_status": deal.odometer_status,
        "demo_mode": is_demo_mode(),
    }


def _party_display_name(deal: Deal, role: str) -> str:
    """The name printed on the paperwork for one party.
    TODO(verify): this should be the legal name returned by the identity
    provider for that party, which isn't stored yet (see the build step
    4 notes in docs/BUILD_LOG.md: DealParty has no legal-name field).
    Until then it's the account's full name, or its username."""
    party = deal.parties.get(role=role)
    if party.user is None:
        raise DocumentError(f"The {role} hasn't joined the deal yet.")
    return party.user.get_full_name().strip() or party.user.get_username()


def handle_outbox_generate_handoff_documents(message: OutboxMessage) -> None:
    """OutboxMessage handler: renders, stores, and records both handoff
    documents. Safe to run more than once for the same deal: a document
    whose data hasn't changed is left alone, and one whose data has
    changed (the odometer was corrected) is superseded by a new version,
    as long as nobody has signed it yet."""
    deal = Deal.objects.get(pk=message.payload["deal_id"])
    if deal.state != DealState.FUNDED:
        # The deal moved on (disputed, refunded) before this ran. Nothing
        # to prepare any more.
        return
    for kind in REQUIRED_HANDOFF_DOCUMENTS:
        _generate_document(deal, kind)


def _generate_document(deal: Deal, kind: str) -> Document | None:
    data = build_document_data(deal, kind)
    existing = current_document(deal, kind)
    if existing is not None:
        if existing.data == data:
            return None  # already up to date, e.g. a retried outbox message
        if existing.signatures.exists():
            raise DocumentError(
                f"{existing} already has a signature and can't be replaced automatically."
            )

    template_name = render.TEMPLATES[kind]
    version = _next_version(deal, kind)
    # The version is printed on the document but kept out of `data`, so
    # the "unchanged data" check above compares only what the paperwork
    # actually says.
    pdf_bytes = render.render_pdf(template_name, {**data, "document_version": version})

    # The id is chosen before saving so the storage key (which contains
    # it) can be written first. If the database save below fails, the
    # stored file is an orphan nobody references, harmless ciphertext.
    document = Document(
        id=uuid.uuid4(),
        deal=deal,
        kind=kind,
        version=version,
        template_name=template_name,
        data=data,
    )
    document.content_storage_key = storage.storage_key_for(document, storage.Variant.UNSIGNED)
    document.content_sha256 = storage.put_pdf(key=document.content_storage_key, pdf_bytes=pdf_bytes)

    with db_transaction.atomic():
        # Same lock sign_document() takes, then re-check: a signature may
        # have landed on the old version while the PDF was rendering.
        Deal.objects.select_for_update().get(pk=deal.pk)
        if existing is not None:
            if existing.signatures.exists():
                raise DocumentError(
                    f"{existing} was signed while a replacement was being prepared."
                )
            existing.status = DocumentStatus.SUPERSEDED
            existing.save(update_fields=["status", "updated_at"])
        document.save()
        DealEvent.objects.create(
            deal=deal,
            event_type="document_generated",
            from_state=deal.state,
            to_state=deal.state,
            data={
                "document_id": str(document.id),
                "kind": kind,
                "version": document.version,
                "content_sha256": document.content_sha256,
                "supersedes": str(existing.id) if existing else None,
            },
        )
    return document


def _next_version(deal: Deal, kind: str) -> int:
    last = Document.objects.filter(deal=deal, kind=kind).order_by("-version").first()
    return (last.version + 1) if last else 1


# --- Step 3: signing ---


def sign_document(
    *,
    document: Document,
    user,
    typed_name: str,
    viewed_sha256: str,
    ip_address: str | None = None,
    user_agent: str = "",
) -> Signature:
    """Records one party's electronic signature on one document version.
    Also writes the consent to the deal's event log (CLAUDE.md section 8:
    every e-signature consent is a DealEvent with a timestamp and IP).

    viewed_sha256 is the fingerprint of the PDF the signer was actually
    shown. If it doesn't match the document's current fingerprint, the
    signature is refused: nobody signs a version they didn't see
    (CLAUDE.md guiding principle, "Agreed terms must match the
    documents")."""
    typed_name = typed_name.strip()
    if not typed_name:
        raise DocumentError("Type your full name to sign.")

    with db_transaction.atomic():
        # Locking the deal row serializes every signature on this deal, so
        # exactly one signer's request sees "that was the last one" and
        # queues finalization.
        deal = Deal.objects.select_for_update().get(pk=document.deal_id)
        document = Document.objects.select_for_update().get(pk=document.pk)

        if deal.state != DealState.FUNDED:
            raise DocumentError("Documents can only be signed at the handoff, after funding.")
        if document.status != DocumentStatus.AWAITING_SIGNATURES:
            raise DocumentError("This version of the document can no longer be signed.")
        if viewed_sha256 != document.content_sha256:
            raise DocumentError(
                "This document changed since you opened it. Please review the latest version."
            )
        party = deal.parties.filter(user=user).first()
        if party is None:
            raise DocumentError("Only the buyer and seller on this deal can sign its documents.")
        if document.signatures.filter(party=party).exists():
            raise DocumentError("You've already signed this document.")

        now = timezone.now()
        signature = Signature.objects.create(
            document=document,
            party=party,
            role=party.role,
            signer=user,
            typed_name=typed_name,
            document_sha256=document.content_sha256,
            consent_text=CONSENT_TEXT,
            signed_at=now,
            ip_address=ip_address,
            user_agent=user_agent[:512],
        )
        DealEvent.objects.create(
            deal=deal,
            event_type="document_signed",
            actor=user,
            from_state=deal.state,
            to_state=deal.state,
            data={
                "document_id": str(document.id),
                "kind": document.kind,
                "version": document.version,
                "role": party.role,
                "document_sha256": document.content_sha256,
                "consent_text": CONSENT_TEXT,
            },
            ip_address=ip_address,
        )

        if _every_current_document_has_all_signatures(deal):
            enqueue(deal=deal, kind="documents.finalize", payload={"deal_id": str(deal.id)})
    return signature


def _every_current_document_has_all_signatures(deal: Deal) -> bool:
    docs = current_documents(deal)
    return len(docs) == len(REQUIRED_HANDOFF_DOCUMENTS) and all(
        _has_all_signatures(doc) for doc in docs
    )


# --- Step 4: finalization ---


def handle_outbox_finalize_documents(message: OutboxMessage) -> None:
    """OutboxMessage handler: produces and stores each signed PDF, then
    moves the deal to documents_signed. Idempotent: documents already
    finalized are skipped, and the transition only happens while the
    deal is still funded."""
    deal = Deal.objects.get(pk=message.payload["deal_id"])
    adapter = get_esign_adapter()

    for document in current_documents(deal):
        if document.status == DocumentStatus.SIGNED:
            continue
        if not _has_all_signatures(document):
            raise DocumentError(f"{document} is missing a signature, can't finalize it.")

        signatures = list(document.signatures.order_by("signed_at"))
        pdf_bytes = adapter.produce_signed_pdf(document=document, signatures=signatures)
        key = storage.storage_key_for(document, storage.Variant.SIGNED)
        # A previous attempt may have crashed between storing the file and
        # saving the row below. That file was never referenced by anything,
        # so replacing it is safe.
        storage.delete_unreferenced(key)
        signed_sha256 = storage.put_pdf(key=key, pdf_bytes=pdf_bytes)

        document.signed_storage_key = key
        document.signed_sha256 = signed_sha256
        document.esign_provider = adapter.provider_name
        document.signed_at = timezone.now()
        document.status = DocumentStatus.SIGNED
        document.save(
            update_fields=[
                "signed_storage_key",
                "signed_sha256",
                "esign_provider",
                "signed_at",
                "status",
                "updated_at",
            ]
        )

    deal.refresh_from_db()
    if deal.state == DealState.FUNDED and all_documents_fully_signed(deal):
        # Local import: apps.deals.services imports this module back
        # (record_odometer -> request_handoff_documents), a module-level
        # import here would be circular.
        from apps.deals.services import complete_document_signing

        complete_document_signing(deal=deal)
