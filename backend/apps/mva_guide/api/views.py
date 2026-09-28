# /api/deals/<id>/checklist/: the buyer's Maryland titling checklist
# (CLAUDE.md section 10). Thin wrappers around interview.py, which holds
# every rule about who can build it and when (buyer only, deal closed).
#
# The frontend walks the questions one at a time, TurboTax style, then
# sends every answer at once. Changing an answer later just sends the
# full set again: the checklist is rebuilt and progress on steps that
# still apply is kept (interview.generate_checklist).
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.deals.models import Deal, DealRole

from .. import interview
from ..models import BuyerChecklist, ChecklistStep

# --- Shapes (these drive the generated TypeScript types) ---


class OptionSerializer(serializers.Serializer):
    value = serializers.CharField()
    # "label" and "help_text" (below) are also attribute names on DRF's
    # own Field class, which mypy flags. They're the right API names, and
    # DRF itself handles a declared field with these names fine.
    label = serializers.CharField()  # type: ignore[assignment]


class QuestionSerializer(serializers.Serializer):
    key = serializers.CharField()
    prompt = serializers.CharField()
    help_text = serializers.CharField()  # type: ignore[assignment]
    options = OptionSerializer(many=True)


class FeeLineSerializer(serializers.Serializer):
    """One estimated fee, traced to its rule and official source."""

    code = serializers.CharField()
    name = serializers.CharField()
    low_cents = serializers.IntegerField()
    high_cents = serializers.IntegerField()
    included_in_total = serializers.BooleanField()
    explanation = serializers.CharField()
    source_url = serializers.CharField()
    source_title = serializers.CharField()
    rule_effective_from = serializers.CharField()


class FeeEstimateSerializer(serializers.Serializer):
    lines = FeeLineSerializer(many=True)
    total_low_cents = serializers.IntegerField()
    total_high_cents = serializers.IntegerField()


class StepSerializer(serializers.ModelSerializer):
    fees = FeeLineSerializer(many=True)
    completed = serializers.SerializerMethodField()

    class Meta:
        model = ChecklistStep
        fields = [
            "id",
            "order",
            "title",
            "explanation",
            "form_number",
            "form_url",
            "optional",
            "fees",
            "source_url",
            "source_title",
            "completed",
        ]

    def get_completed(self, step: ChecklistStep) -> bool:
        return step.completed_at is not None


class ProgressSerializer(serializers.Serializer):
    completed = serializers.IntegerField()
    total = serializers.IntegerField()


class ChecklistSerializer(serializers.Serializer):
    generated_at = serializers.DateTimeField()
    answers = serializers.DictField(child=serializers.CharField())
    fee_estimate = FeeEstimateSerializer()
    steps = StepSerializer(many=True)
    progress = ProgressSerializer()


class ChecklistPageSerializer(serializers.Serializer):
    questions = QuestionSerializer(many=True)
    checklist = ChecklistSerializer(allow_null=True)


class AnswersSerializer(serializers.Serializer):
    answers = serializers.DictField(child=serializers.CharField())


class StepUpdateSerializer(serializers.Serializer):
    completed = serializers.BooleanField()


# --- Views ---


def _questions() -> list[dict]:
    return [
        {
            "key": q.key,
            "prompt": q.prompt,
            "help_text": q.help_text,
            "options": [{"value": value, "label": label} for value, label in q.options],
        }
        for q in interview.QUESTIONS
    ]


def _checklist(checklist: BuyerChecklist | None) -> dict | None:
    if checklist is None:
        return None
    completed, total = interview.progress(checklist)
    return {
        "generated_at": checklist.generated_at,
        "answers": checklist.answers,
        "fee_estimate": checklist.fee_estimate,
        # Model instances, not StepSerializer output: ChecklistPageSerializer
        # serializes the whole page, steps included, in one pass.
        "steps": list(checklist.steps.order_by("order")),
        "progress": {"completed": completed, "total": total},
    }


def _buyers_deal(request, deal_id) -> Deal:
    """Only the buyer has a checklist. Anyone else, including the seller,
    gets a 404, the same as a deal that doesn't exist."""
    return get_object_or_404(Deal, pk=deal_id, parties__user=request.user, parties__role=DealRole.BUYER)


def _page(deal: Deal) -> dict:
    checklist = BuyerChecklist.objects.filter(deal=deal).first()
    return ChecklistPageSerializer({"questions": _questions(), "checklist": _checklist(checklist)}).data


class ChecklistView(APIView):
    @extend_schema(responses=ChecklistPageSerializer)
    def get(self, request, deal_id):
        return Response(_page(_buyers_deal(request, deal_id)))

    @extend_schema(request=AnswersSerializer, responses=ChecklistPageSerializer)
    def put(self, request, deal_id):
        deal = _buyers_deal(request, deal_id)
        data = AnswersSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        interview.generate_checklist(deal=deal, user=request.user, answers=data.validated_data["answers"])
        return Response(_page(deal))


class ChecklistStepView(APIView):
    @extend_schema(request=StepUpdateSerializer, responses=ChecklistPageSerializer)
    def patch(self, request, deal_id, step_id):
        deal = _buyers_deal(request, deal_id)
        step = get_object_or_404(ChecklistStep, pk=step_id, checklist__deal=deal)
        data = StepUpdateSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        interview.set_step_completed(step=step, user=request.user, completed=data.validated_data["completed"])
        return Response(_page(deal))
