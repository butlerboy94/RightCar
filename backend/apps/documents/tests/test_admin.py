# The ops admin for documents: pages render, nothing can be added or
# deleted, and each document page carries working 15-minute view links
# for the logged-in staff member. Two real bugs were caught here during
# build step 5 (see docs/BUILD_LOG.md), both only visible by actually
# rendering the admin page.
import re

import pytest

from apps.deals import services as deal_services
from apps.deals.tests.builders import build_deal_at
from apps.deals.tests.factories import UserFactory
from apps.documents.models import DocumentKind
from apps.documents.services import current_document
from apps.documents.tests.helpers import generate_and_sign_all

pytestmark = pytest.mark.django_db


@pytest.fixture
def staff_client(client):
    client.force_login(UserFactory(is_staff=True, is_superuser=True))
    return client


@pytest.fixture
def signed_document():
    deal, _terms = build_deal_at("funded")
    deal_services.record_odometer(deal=deal, odometer_reading_miles=42_000)
    deal = generate_and_sign_all(deal)
    return current_document(deal, DocumentKind.BILL_OF_SALE)


def test_document_page_has_working_view_links(staff_client, signed_document):
    response = staff_client.get(f"/admin/documents/document/{signed_document.pk}/change/")
    assert response.status_code == 200

    links = re.findall(r'href="(/documents/view/[^"]+)"', response.content.decode())
    assert len(links) == 2, "expected an unsigned and a signed link"
    for link in links:
        assert staff_client.get(link).status_code == 200


def test_documents_cannot_be_added_or_deleted_from_admin(staff_client, signed_document):
    assert staff_client.get("/admin/documents/document/add/").status_code == 403
    delete_url = f"/admin/documents/document/{signed_document.pk}/delete/"
    assert staff_client.get(delete_url).status_code == 403
