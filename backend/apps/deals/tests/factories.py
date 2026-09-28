# Test fixtures shared across the deals test suite.
import factory
from django.contrib.auth import get_user_model


class UserFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = get_user_model()
        skip_postgeneration_save = True

    # apps.accounts.User has no username, email is the login.
    email = factory.Sequence(lambda n: f"user{n}@example.com")
    full_name = factory.Sequence(lambda n: f"Test Person {n}")


# A syntactically valid 17-character VIN (a real 2003 Honda Accord's, as
# it happens), used wherever a test just needs "a VIN", not a specific one.
SAMPLE_VIN = "1HGCM82633A004352"
