# Shared base model: every RightCar model gets a UUID primary key (never
# a sequential integer, so deal/party/terms IDs are never guessable or
# leak how many rows exist) and created/updated timestamps for free.
import uuid

from django.db import models


class BaseModel(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True
