# Generic HMAC-SHA256 webhook signing and verification. Real providers
# each have their own scheme (this is where that mapping lives once one
# is chosen, CLAUDE.md D10), every mock in v1 uses this same scheme with
# its own shared secret so the verification code path is genuinely
# exercised end to end (CLAUDE.md section 8: "webhook signatures are
# always verified").
import hashlib
import hmac


def sign_payload(payload_bytes: bytes, secret: str) -> str:
    return hmac.new(secret.encode(), payload_bytes, hashlib.sha256).hexdigest()


def verify_signature(payload_bytes: bytes, signature: str, secret: str) -> bool:
    if not signature:
        return False
    expected = sign_payload(payload_bytes, secret)
    return hmac.compare_digest(expected, signature)
