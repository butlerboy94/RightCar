# Shared base model: every RightCar model gets a UUID primary key (never
# a sequential integer, so deal/party/terms IDs are never guessable or
# leak how many rows exist) and created/updated timestamps for free.
import uuid

from django.conf import settings
from django.db import models


class BaseModel(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class IdempotencyKey(BaseModel):
    """Backs run_idempotent() in idempotency.py (CLAUDE.md section 5.5).
    Defined here, not in idempotency.py, because Django only auto-imports
    <app>/models.py to discover models, a model defined anywhere else
    never gets registered (no migrations, no table) unless something
    else happens to import that module first."""

    key = models.CharField(max_length=64)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="idempotency_keys"
    )
    action = models.CharField(max_length=128)
    request_hash = models.CharField(max_length=64)
    # Whatever compute() returned, must be JSON-serializable.
    response = models.JSONField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "action", "key"], name="core_idempotency_key_unique"),
        ]
