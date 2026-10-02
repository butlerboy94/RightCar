# apps.documents.storage and the view endpoint: documents are encrypted
# at rest, integrity-checked on every read, immutable once written, and
# only viewable through a 15-minute link that works solely for the user
# it was issued to (CLAUDE.md section 8, D14).
import time
from unittest import mock

import pytest
from django.contrib.auth.models import Group
from django.core.files.storage import storages

from apps.deals import services as deal_services
from apps.deals.models import DealRole
from apps.deals.tests.builders import build_deal_at
from apps.deals.tests.factories import UserFactory
from apps.documents import storage
from apps.documents.models import DocumentKind
from apps.documents.services import current_document
from apps.documents.tests.helpers import generate_and_sign_all, run_document_outbox_messages

pytestmark = pytest.mark.django_db


@pytest.fixture
def document():
    deal, _terms = build_deal_at("funded")
    deal_services.record_odometer(deal=deal, odometer_reading_miles=42_000)
    run_document_outbox_messages()
    return current_document(deal, DocumentKind.BILL_OF_SALE)


def _party_user(document, role):
    return document.deal.parties.get(role=role).user


# --- Storage ---


def test_stored_file_is_ciphertext_not_a_pdf(document):
    with storages["documents"].open(document.content_storage_key, "rb") as handle:
        raw = handle.read()
    assert not raw.startswith(b"%PDF")
    assert document.deal.vin.encode() not in raw


def test_storage_key_contains_only_ids(document):
    key = document.content_storage_key
    assert str(document.deal_id) in key and str(document.id) in key
    assert document.deal.vin not in key


def test_stored_documents_are_never_overwritten(document):
    with pytest.raises(FileExistsError):
        storage.put_pdf(key=document.content_storage_key, pdf_bytes=b"%PDF-forged")


def test_a_hash_mismatch_is_never_served(document):
    document.content_sha256 = "0" * 64
    with pytest.raises(storage.DocumentIntegrityError):
        storage.read_document_pdf(document, storage.Variant.UNSIGNED)


# --- Minting links (the permission check) ---


def ops_staff():
    """Staff who may read documents: the "Ops" group (apps/ops). Plain
    staff can't (CLAUDE.md section 8)."""
    user = UserFactory(is_staff=True)
    user.groups.add(Group.objects.get(name="Ops"))
    return user


def test_both_parties_and_staff_can_get_a_link(document):
    staff = ops_staff()
    for user in (_party_user(document, DealRole.BUYER), _party_user(document, DealRole.SELLER), staff):
        assert storage.create_view_url(document=document, user=user).startswith("/documents/view/")


def test_a_stranger_cannot_get_a_link(document):
    with pytest.raises(storage.DocumentAccessDenied):
        storage.create_view_url(document=document, user=UserFactory())


def test_no_signed_link_before_signing(document):
    buyer = _party_user(document, DealRole.BUYER)
    with pytest.raises(FileNotFoundError):
        storage.create_view_url(document=document, user=buyer, variant=storage.Variant.SIGNED)


# --- Opening links (the view) ---


def test_party_opens_their_link_and_gets_the_exact_pdf(client, document):
    buyer = _party_user(document, DealRole.BUYER)
    url = storage.create_view_url(document=document, user=buyer)
    client.force_login(buyer)

    response = client.get(url)

    assert response.status_code == 200
    assert response["Content-Type"] == "application/pdf"
    assert "no-store" in response["Cache-Control"]
    assert response["Referrer-Policy"] == "no-referrer"
    assert storage.sha256_hex(response.content) == document.content_sha256


def test_signed_copy_is_viewable_after_signing(client, document):
    deal = generate_and_sign_all(document.deal)
    signed_doc = current_document(deal, DocumentKind.BILL_OF_SALE)
    seller = _party_user(signed_doc, DealRole.SELLER)
    url = storage.create_view_url(document=signed_doc, user=seller, variant=storage.Variant.SIGNED)
    client.force_login(seller)

    response = client.get(url)

    assert response.status_code == 200
    assert storage.sha256_hex(response.content) == signed_doc.signed_sha256


def test_link_is_useless_to_anyone_but_its_owner(client, document):
    buyer = _party_user(document, DealRole.BUYER)
    seller = _party_user(document, DealRole.SELLER)
    url = storage.create_view_url(document=document, user=buyer)

    # Logged out.
    assert client.get(url).status_code == 403
    # The other party on the same deal, who could mint their own link.
    client.force_login(seller)
    assert client.get(url).status_code == 403


def test_expired_link_is_refused(client, document):
    buyer = _party_user(document, DealRole.BUYER)
    issued_at = time.time() - storage.VIEW_LINK_MAX_AGE_SECONDS - 1
    with mock.patch("time.time", return_value=issued_at):
        url = storage.create_view_url(document=document, user=buyer)
    client.force_login(buyer)

    response = client.get(url)

    assert response.status_code == 403
    assert b"expired" in response.content


def test_link_just_inside_the_window_still_works(client, document):
    buyer = _party_user(document, DealRole.BUYER)
    issued_at = time.time() - storage.VIEW_LINK_MAX_AGE_SECONDS + 30
    with mock.patch("time.time", return_value=issued_at):
        url = storage.create_view_url(document=document, user=buyer)
    client.force_login(buyer)
    assert client.get(url).status_code == 200


def test_tampered_link_is_refused(client, document):
    buyer = _party_user(document, DealRole.BUYER)
    url = storage.create_view_url(document=document, user=buyer)
    client.force_login(buyer)
    tampered = url[:-3] + ("A" if url[-3] != "A" else "B") + url[-2:]
    assert client.get(tampered).status_code == 403


def test_access_is_rechecked_when_the_link_is_opened(client, document):
    staff = ops_staff()
    url = storage.create_view_url(document=document, user=staff)
    staff.is_staff = False
    staff.save()
    client.force_login(staff)
    assert client.get(url).status_code == 403
