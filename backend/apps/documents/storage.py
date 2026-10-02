# Private document storage and expiring view links (CLAUDE.md section 8:
# "Documents are private. Stored encrypted in object storage, accessed
# only through [links] that expire in 15 minutes, generated per request
# after a permission check.")
#
# How that is met here:
#
# 1. Encrypted: every PDF is encrypted with apps.core.encryption before
#    it is written, so the storage backend (local disk in dev and tests,
#    S3-compatible object storage in prod, chosen by the "documents"
#    alias in settings.STORAGES) only ever holds ciphertext.
#
# 2. Expiring links: because the stored bytes are ciphertext, a storage
#    provider's own presigned URL would hand the viewer an unreadable
#    blob. Instead create_view_url() mints a Django-signed token that
#    names the document, which variant (unsigned or signed), and the user
#    it was issued to, and views.view_document serves it only within
#    VIEW_LINK_MAX_AGE_SECONDS. Same guarantees as a presigned URL
#    (tamper-proof, expires in 15 minutes, issued per request after a
#    permission check) plus two a presigned URL can't give: the link is
#    useless to anyone but the user it was issued to, and the permission
#    check runs again when the link is opened. See CLAUDE.md D14.
#
# 3. Integrity: every read re-hashes the decrypted PDF and refuses to
#    serve it if the hash no longer matches what was recorded at write
#    time.
import hashlib
from dataclasses import dataclass

from django.core import signing
from django.core.files.base import ContentFile
from django.core.files.storage import Storage, storages
from django.urls import reverse

from apps.core.encryption import decrypt_bytes, encrypt_bytes
from apps.deals.models import Deal

from .models import Document

# CLAUDE.md section 8: links expire in 15 minutes.
VIEW_LINK_MAX_AGE_SECONDS = 15 * 60

# Namespaces the signed token so a token minted for some other purpose
# with Django's signer can never be replayed as a document link.
_SIGNING_SALT = "rightcar.documents.view-link"


class Variant:
    """Which PDF of a Document a link points at."""

    UNSIGNED = "unsigned"
    SIGNED = "signed"


class DocumentAccessDenied(Exception):
    """The user is not allowed to see this document."""


class DocumentIntegrityError(Exception):
    """A stored PDF no longer matches the hash recorded when it was
    written. Never serve it, flag it for ops."""


class InvalidViewLink(Exception):
    """A view link was tampered with, expired, or issued to someone else."""


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _storage() -> Storage:
    return storages["documents"]


def storage_key_for(document: Document, variant: str) -> str:
    """Where a document's PDF lives inside the storage backend. Keyed by
    UUIDs only, never by names or VINs, so a bucket listing leaks
    nothing about who bought what."""
    return f"deals/{document.deal_id}/documents/{document.id}/{variant}.pdf.enc"


def put_pdf(*, key: str, pdf_bytes: bytes) -> str:
    """Encrypts and writes a PDF. Returns the SHA-256 of the plain PDF,
    which the caller stores on the Document. Refuses to overwrite: a
    stored document is immutable, a changed document is a new version
    with a new key."""
    storage = _storage()
    if storage.exists(key):
        raise FileExistsError(f"Refusing to overwrite stored document {key!r}.")
    saved_name = storage.save(key, ContentFile(encrypt_bytes(pdf_bytes)))
    if saved_name != key:
        # Some backends rename on collision instead of failing. That
        # would silently decouple the Document row from its file.
        raise FileExistsError(f"Storage saved {key!r} as {saved_name!r}, refusing to continue.")
    return sha256_hex(pdf_bytes)


def delete_unreferenced(key: str) -> None:
    """Removes a file left behind by a crashed write that no Document row
    ever pointed at. Only call it for a key you have just confirmed is
    unreferenced, stored documents are otherwise never deleted."""
    storage = _storage()
    if storage.exists(key):
        storage.delete(key)


def get_pdf(*, key: str, expected_sha256: str) -> bytes:
    """Reads, decrypts, and integrity-checks a stored PDF."""
    with _storage().open(key, "rb") as handle:
        pdf_bytes = decrypt_bytes(handle.read())
    if sha256_hex(pdf_bytes) != expected_sha256:
        raise DocumentIntegrityError(f"Stored document {key!r} does not match its recorded hash.")
    return pdf_bytes


def read_document_pdf(document: Document, variant: str) -> bytes:
    if variant == Variant.SIGNED:
        if not document.signed_storage_key:
            raise FileNotFoundError("This document has not been fully signed yet.")
        return get_pdf(key=document.signed_storage_key, expected_sha256=document.signed_sha256)
    return get_pdf(key=document.content_storage_key, expected_sha256=document.content_sha256)


def user_can_view_deal_documents(user, deal: Deal) -> bool:
    """Buyers and sellers see only their own deals' documents. Staff who
    may view documents (the "Ops" group, superusers) can see any. Other
    staff can't (CLAUDE.md section 8: ops staff see only what they need)."""
    if not getattr(user, "is_authenticated", False):
        return False
    if user.is_staff and user.has_perm("documents.view_document"):
        return True
    return deal.parties.filter(user=user).exists()


def create_view_url(*, document: Document, user, variant: str = Variant.UNSIGNED) -> str:
    """Permission check first, then a fresh signed link that expires in
    15 minutes. Generate a new one per request, never store these."""
    if variant not in (Variant.UNSIGNED, Variant.SIGNED):
        raise ValueError(f"Unknown document variant {variant!r}.")
    if not user_can_view_deal_documents(user, document.deal):
        raise DocumentAccessDenied("You don't have access to this deal's documents.")
    if variant == Variant.SIGNED and not document.signed_storage_key:
        raise FileNotFoundError("This document has not been fully signed yet.")
    # The token is signed, not encrypted: anyone holding it can read the
    # document id, variant, and user id inside. None of those are
    # sensitive on their own, and the signature stops them being changed.
    token = signing.dumps(
        {"d": str(document.id), "v": variant, "u": str(user.pk)},
        salt=_SIGNING_SALT,
        compress=True,
    )
    return reverse("documents:view", kwargs={"token": token})


@dataclass(frozen=True)
class ViewLink:
    document_id: str
    variant: str
    user_id: str


def parse_view_token(token: str, *, user) -> ViewLink:
    """Validates a view link's token for the user opening it. Raises
    InvalidViewLink for anything that isn't a fresh, untampered link
    issued to this exact user."""
    try:
        payload = signing.loads(token, salt=_SIGNING_SALT, max_age=VIEW_LINK_MAX_AGE_SECONDS)
    except signing.SignatureExpired as exc:
        raise InvalidViewLink("This link has expired. Open the document again to get a new one.") from exc
    except signing.BadSignature as exc:
        raise InvalidViewLink("This link is not valid.") from exc
    if not getattr(user, "is_authenticated", False) or str(user.pk) != payload["u"]:
        raise InvalidViewLink("This link was issued to a different account.")
    return ViewLink(document_id=payload["d"], variant=payload["v"], user_id=payload["u"])
