# The handoff paperwork flow (apps.documents.services): generation from
# the recorded odometer, every rule sign_document() enforces, and
# finalization moving the deal to documents_signed. CLAUDE.md section 16
# build step 5's definition of done: signed PDFs are generated, hashed,
# stored privately, and viewable through expiring links (the last part
# is covered in test_storage_and_links.py).
import pytest

from apps.deals import services as deal_services
from apps.deals.guards import GuardError
from apps.deals.models import DealEvent, DealRole, OdometerStatus
from apps.deals.states import DealState
from apps.deals.tests.builders import build_deal_at
from apps.deals.tests.factories import UserFactory
from apps.deals.transitions import transition
from apps.documents import render, storage
from apps.documents.models import Document, DocumentKind, DocumentStatus, Signature
from apps.documents.services import (
    DocumentError,
    current_document,
    current_documents,
    sign_document,
)
from apps.documents.tests.helpers import (
    TEST_IP,
    generate_and_sign_all,
    run_document_outbox_messages,
    sign,
)
from apps.integrations.models import OutboxMessage

pytestmark = pytest.mark.django_db


@pytest.fixture
def funded_deal():
    deal, _terms = build_deal_at("funded")
    for role, (first, last) in {
        DealRole.BUYER: ("Bea", "Buyer"),
        DealRole.SELLER: ("Sam", "Seller"),
    }.items():
        user = deal.parties.get(role=role).user
        user.first_name, user.last_name = first, last
        user.save()
    return deal


def _users(deal):
    return (
        deal.parties.get(role=DealRole.BUYER).user,
        deal.parties.get(role=DealRole.SELLER).user,
    )


def _with_documents(deal, miles=42_000):
    deal_services.record_odometer(deal=deal, odometer_reading_miles=miles)
    run_document_outbox_messages()
    deal.refresh_from_db()
    return deal


# --- Generation ---


def test_odometer_can_only_be_recorded_once_funded():
    deal, _terms = build_deal_at("terms_agreed")
    with pytest.raises(DocumentError):
        deal_services.record_odometer(deal=deal, odometer_reading_miles=42_000)


def test_recording_odometer_queues_generation_instead_of_rendering_inline(funded_deal):
    deal_services.record_odometer(deal=funded_deal, odometer_reading_miles=42_000)
    # Nothing rendered or stored inside the call (CLAUDE.md section 17
    # rule 8), just an outbox message.
    assert Document.objects.filter(deal=funded_deal).count() == 0
    assert OutboxMessage.objects.filter(deal=funded_deal, kind="documents.generate_handoff").exists()


def test_generation_renders_hashes_and_stores_both_documents(funded_deal):
    deal = _with_documents(funded_deal)
    docs = current_documents(deal)
    assert {d.kind for d in docs} == {DocumentKind.BILL_OF_SALE, DocumentKind.ODOMETER_DISCLOSURE}
    for doc in docs:
        assert doc.version == 1
        assert doc.status == DocumentStatus.AWAITING_SIGNATURES
        assert len(doc.content_sha256) == 64
        pdf = storage.read_document_pdf(doc, storage.Variant.UNSIGNED)
        assert pdf.startswith(b"%PDF")
        assert storage.sha256_hex(pdf) == doc.content_sha256
    assert DealEvent.objects.filter(deal=deal, event_type="document_generated").count() == 2


def test_document_data_comes_from_the_agreed_terms_and_handoff(funded_deal):
    deal = _with_documents(funded_deal, miles=87_654)
    terms = deal.terms_versions.first()
    data = current_document(deal, DocumentKind.BILL_OF_SALE).data
    assert data["price_cents"] == terms.price_cents
    assert data["odometer_miles"] == 87_654
    assert data["seller_name"] == "Sam Seller"
    assert data["buyer_name"] == "Bea Buyer"
    assert data["vin"] == deal.vin

    html = render.render_html(render.TEMPLATES[DocumentKind.BILL_OF_SALE], data)
    assert "$25,000.00" in html
    assert "87,654" in html
    assert deal.vin in html
    # Mocks are on in tests, so the paperwork must say it's a demo
    # (CLAUDE.md section 17 rule 14).
    assert "DEMO DOCUMENT" in html


def test_odometer_disclosure_marks_the_sellers_mileage_statement(funded_deal):
    deal_services.record_odometer(
        deal=funded_deal,
        odometer_reading_miles=99_999,
        odometer_status=OdometerStatus.EXCEEDS_MECHANICAL_LIMITS,
    )
    run_document_outbox_messages()
    data = current_document(funded_deal, DocumentKind.ODOMETER_DISCLOSURE).data
    assert data["odometer_status"] == OdometerStatus.EXCEEDS_MECHANICAL_LIMITS
    html = render.render_html(render.TEMPLATES[DocumentKind.ODOMETER_DISCLOSURE], data)
    assert html.count(">X</span>") == 1


def test_rerunning_generation_with_unchanged_data_is_a_no_op(funded_deal):
    deal = _with_documents(funded_deal)
    deal_services.record_odometer(deal=deal, odometer_reading_miles=42_000)
    run_document_outbox_messages()
    assert Document.objects.filter(deal=deal).count() == 2


def test_correcting_odometer_before_signing_supersedes_the_old_versions(funded_deal):
    deal = _with_documents(funded_deal, miles=42_000)
    old = current_document(deal, DocumentKind.BILL_OF_SALE)

    _with_documents(deal, miles=42_100)

    old.refresh_from_db()
    new = current_document(deal, DocumentKind.BILL_OF_SALE)
    assert old.status == DocumentStatus.SUPERSEDED
    assert new.version == 2
    assert new.data["odometer_miles"] == 42_100
    assert new.content_sha256 != old.content_sha256


def test_odometer_is_locked_after_the_first_signature(funded_deal):
    deal = _with_documents(funded_deal)
    _buyer, seller = _users(deal)
    sign(current_document(deal, DocumentKind.BILL_OF_SALE), seller)
    with pytest.raises(DocumentError):
        deal_services.record_odometer(deal=deal, odometer_reading_miles=50_000)
    deal.refresh_from_db()
    assert deal.odometer_reading_miles == 42_000


# --- Signing rules ---


def test_signature_records_the_audit_trail_and_a_consent_event(funded_deal):
    deal = _with_documents(funded_deal)
    _buyer, seller = _users(deal)
    doc = current_document(deal, DocumentKind.BILL_OF_SALE)

    signature = sign(doc, seller, typed_name="  Sam Seller  ")

    assert signature.role == DealRole.SELLER
    assert signature.typed_name == "Sam Seller"
    assert signature.document_sha256 == doc.content_sha256
    assert signature.ip_address == TEST_IP
    assert signature.consent_text
    event = DealEvent.objects.get(deal=deal, event_type="document_signed")
    assert event.actor == seller
    assert event.ip_address == TEST_IP
    assert event.data["document_sha256"] == doc.content_sha256
    assert event.data["consent_text"] == signature.consent_text


def test_signing_a_version_you_did_not_see_is_refused(funded_deal):
    deal = _with_documents(funded_deal)
    _buyer, seller = _users(deal)
    doc = current_document(deal, DocumentKind.BILL_OF_SALE)
    with pytest.raises(DocumentError, match="changed"):
        sign_document(document=doc, user=seller, typed_name="Sam Seller", viewed_sha256="0" * 64)
    assert not Signature.objects.exists()


def test_a_superseded_version_cannot_be_signed(funded_deal):
    deal = _with_documents(funded_deal, miles=42_000)
    old = current_document(deal, DocumentKind.BILL_OF_SALE)
    _with_documents(deal, miles=42_100)
    _buyer, seller = _users(deal)
    old.refresh_from_db()
    with pytest.raises(DocumentError):
        sign(old, seller)


def test_only_the_deals_parties_can_sign(funded_deal):
    deal = _with_documents(funded_deal)
    with pytest.raises(DocumentError, match="Only the buyer and seller"):
        sign(current_document(deal, DocumentKind.BILL_OF_SALE), UserFactory())


def test_each_party_signs_each_document_once(funded_deal):
    deal = _with_documents(funded_deal)
    _buyer, seller = _users(deal)
    doc = current_document(deal, DocumentKind.BILL_OF_SALE)
    sign(doc, seller)
    with pytest.raises(DocumentError, match="already signed"):
        sign(doc, seller)


def test_a_blank_typed_name_is_refused(funded_deal):
    deal = _with_documents(funded_deal)
    _buyer, seller = _users(deal)
    with pytest.raises(DocumentError):
        sign(current_document(deal, DocumentKind.BILL_OF_SALE), seller, typed_name="   ")


def test_documents_cannot_be_signed_once_the_deal_leaves_funded(funded_deal):
    deal = _with_documents(funded_deal)
    deal_services.dispute_deal(deal=deal, reason="test")
    _buyer, seller = _users(deal)
    with pytest.raises(DocumentError, match="handoff"):
        sign(current_document(deal, DocumentKind.BILL_OF_SALE), seller)


def test_signatures_are_append_only(funded_deal):
    deal = _with_documents(funded_deal)
    _buyer, seller = _users(deal)
    signature = sign(current_document(deal, DocumentKind.BILL_OF_SALE), seller)
    signature.typed_name = "Someone Else"
    with pytest.raises(NotImplementedError):
        signature.save()
    with pytest.raises(NotImplementedError):
        signature.delete()


# --- Finalization and the documents_signed guard ---


def test_partial_signatures_do_not_finalize_or_advance_the_deal(funded_deal):
    deal = _with_documents(funded_deal)
    buyer, seller = _users(deal)
    for doc in current_documents(deal):
        sign(doc, seller)
    sign(current_document(deal, DocumentKind.BILL_OF_SALE), buyer)

    assert not OutboxMessage.objects.filter(deal=deal, kind="documents.finalize").exists()
    run_document_outbox_messages()
    deal.refresh_from_db()
    assert deal.state == DealState.FUNDED


def test_guard_rejects_documents_signed_without_real_signatures(funded_deal):
    deal = _with_documents(funded_deal)
    with pytest.raises(GuardError):
        transition(deal_id=deal.id, to_state=DealState.DOCUMENTS_SIGNED, event_type="test")


def test_last_signature_finalizes_stores_signed_pdfs_and_advances_the_deal(funded_deal):
    deal = generate_and_sign_all(_with_documents(funded_deal))

    assert deal.state == DealState.DOCUMENTS_SIGNED
    for doc in current_documents(deal):
        assert doc.status == DocumentStatus.SIGNED
        assert doc.esign_provider == "builtin"
        assert doc.signed_at is not None
        signed_pdf = storage.read_document_pdf(doc, storage.Variant.SIGNED)
        unsigned_pdf = storage.read_document_pdf(doc, storage.Variant.UNSIGNED)
        assert signed_pdf.startswith(b"%PDF")
        assert storage.sha256_hex(signed_pdf) == doc.signed_sha256
        assert doc.signed_sha256 != doc.content_sha256
        # The signed copy adds a signature certificate page.
        assert len(signed_pdf) > len(unsigned_pdf)
        assert doc.signatures.count() == 2


def test_finalization_is_idempotent(funded_deal):
    deal = generate_and_sign_all(_with_documents(funded_deal))
    before = {d.id: d.signed_sha256 for d in current_documents(deal)}

    # Replay the finalize message, as a crashed-and-restarted worker would.
    message = OutboxMessage.objects.get(deal=deal, kind="documents.finalize")
    from apps.documents.services import handle_outbox_finalize_documents

    handle_outbox_finalize_documents(message)

    deal.refresh_from_db()
    assert deal.state == DealState.DOCUMENTS_SIGNED
    assert {d.id: d.signed_sha256 for d in current_documents(deal)} == before


def test_every_render_is_given_the_document_version(funded_deal):
    # Regression: the version was once left out of the render context,
    # printing "Bill of sale v" with no number on every page.
    from unittest import mock

    with mock.patch.object(render, "render_pdf", wraps=render.render_pdf) as spy:
        deal = generate_and_sign_all(_with_documents(funded_deal))
    # 2 unsigned renders plus 2 signed renders.
    assert spy.call_count == 4
    for call in spy.call_args_list:
        _template, context = call.args
        assert isinstance(context["document_version"], int)
    assert deal.state == DealState.DOCUMENTS_SIGNED
