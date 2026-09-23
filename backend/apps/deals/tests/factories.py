# Test fixtures shared across the deals test suite.
import factory
from django.contrib.auth import get_user_model


class UserFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = get_user_model()
        skip_postgeneration_save = True

    username = factory.Sequence(lambda n: f"user{n}")
    email = factory.LazyAttribute(lambda obj: f"{obj.username}@example.com")


# A syntactically valid 17-character VIN (a real 2003 Honda Accord's, as
# it happens), used wherever a test just needs "a VIN", not a specific one.
SAMPLE_VIN = "1HGCM82633A004352"
