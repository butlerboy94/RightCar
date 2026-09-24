# apps.core.encryption: round trips, tamper detection, a missing key
# failing loudly, and encrypted model fields holding only ciphertext in
# the database (checked with raw SQL, bypassing the field's decryption).
import pytest
from django.core.exceptions import ImproperlyConfigured
from django.db import connection

from apps.core.encryption import (
    DecryptionError,
    decrypt_bytes,
    decrypt_str,
    encrypt_bytes,
    encrypt_str,
)


def test_bytes_round_trip_and_ciphertext_differs():
    token = encrypt_bytes(b"%PDF-1.7 secret")
    assert b"secret" not in token
    assert decrypt_bytes(token) == b"%PDF-1.7 secret"


def test_same_plaintext_encrypts_differently_each_time():
    # Random IV per encryption, so equal values can't be spotted by
    # comparing ciphertexts.
    assert encrypt_str("Jane Seller") != encrypt_str("Jane Seller")


def test_tampered_ciphertext_is_rejected():
    token = bytearray(encrypt_bytes(b"hello"))
    token[-5] ^= 0x01
    with pytest.raises(DecryptionError):
        decrypt_bytes(bytes(token))


def test_a_different_key_cannot_decrypt(settings):
    token = encrypt_str("Jane Seller")
    settings.FIELD_ENCRYPTION_KEY = "some-other-key"
    with pytest.raises(DecryptionError):
        decrypt_str(token)


def test_missing_key_fails_loudly(settings):
    settings.FIELD_ENCRYPTION_KEY = ""
    with pytest.raises(ImproperlyConfigured):
        encrypt_str("anything")


@pytest.mark.django_db
def test_encrypted_fields_store_only_ciphertext():
    from apps.deals import services as deal_services
    from apps.deals.tests.builders import build_deal_at
    from apps.documents.services import current_documents
    from apps.documents.tests.helpers import run_document_outbox_messages, sign

    deal, _terms = build_deal_at("funded")
    seller = deal.parties.get(role="seller").user
    seller.first_name, seller.last_name = "Jane", "Seller"
    seller.save()
    deal_services.record_odometer(deal=deal, odometer_reading_miles=42_000)
    run_document_outbox_messages()
    document = current_documents(deal)[0]
    signature = sign(document, seller, typed_name="Jane Seller")

    with connection.cursor() as cursor:
        cursor.execute("SELECT typed_name FROM documents_signature WHERE id = %s", [signature.id])
        raw_name = cursor.fetchone()[0]
        cursor.execute("SELECT data FROM documents_document WHERE id = %s", [document.id])
        raw_data = cursor.fetchone()[0]

    assert "Jane" not in raw_name
    assert "Jane" not in raw_data and deal.vin not in raw_data
    # And the ORM transparently decrypts both.
    signature.refresh_from_db()
    document.refresh_from_db()
    assert signature.typed_name == "Jane Seller"
    assert document.data["seller_name"] == "Jane Seller"
