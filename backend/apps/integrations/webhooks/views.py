# One generic endpoint for every provider, /webhooks/<provider>/. Always
# responds quickly, even for a duplicate (CLAUDE.md section 5.4 step 4),
# processing happens asynchronously via a Celery task, never inline here.
from django.http import HttpResponse, HttpResponseBadRequest
from django.views.decorators.csrf import csrf_exempt

from ..tasks import process_inbound_webhook
from .ingest import WebhookSignatureError, ingest_webhook


@csrf_exempt
def receive_webhook(request, provider: str) -> HttpResponse:
    if request.method != "POST":
        return HttpResponseBadRequest("POST only")

    # Real providers each put their signature in their own header, that
    # mapping lives here once one is chosen (CLAUDE.md D10). Every mock
    # in v1 uses X-Signature.
    signature = request.headers.get("X-Signature", "")
    try:
        result = ingest_webhook(provider=provider, payload_bytes=request.body, signature=signature)
    except WebhookSignatureError:
        return HttpResponse(status=401)
    except (ValueError, KeyError):
        # Malformed JSON or a missing event_id, reject rather than 500.
        return HttpResponseBadRequest("Malformed webhook payload")

    if result.created:
        process_inbound_webhook.delay(str(result.webhook.id))
    return HttpResponse(status=200)
