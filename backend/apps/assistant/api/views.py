# /api/assistant/: ask the assistant one question (CLAUDE.md section 9).
# A thin wrapper around services.ask(), which holds the rules. The view
# only checks who is asking: a deal someone isn't a party to is a 404,
# the same as everywhere else in the API.
#
# Conversations aren't stored on the server. The browser sends the last
# few turns with each question, and they're capped so a long history
# can't run up the model bill.
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.deals.models import Deal, DealParty

from .. import services
from ..client import Turn

MAX_QUESTION_CHARS = 1000
MAX_TURN_CHARS = 4000
MAX_HISTORY_TURNS = 10


class AssistantTurnSerializer(serializers.Serializer):
    role = serializers.ChoiceField(choices=["user", "assistant"])
    text = serializers.CharField(max_length=MAX_TURN_CHARS)


class AssistantQuestionSerializer(serializers.Serializer):
    question = serializers.CharField(max_length=MAX_QUESTION_CHARS)
    deal_id = serializers.UUIDField(
        required=False, allow_null=True, help_text="The deal to ask about. Leave out for general questions."
    )
    history = AssistantTurnSerializer(many=True, required=False, default=list)

    def validate_history(self, value):
        if len(value) > MAX_HISTORY_TURNS:
            raise serializers.ValidationError(f"Send at most the last {MAX_HISTORY_TURNS} messages.")
        return value


class AssistantAnswerSerializer(serializers.Serializer):
    answer = serializers.CharField()
    knows_answer = serializers.BooleanField(help_text="False when the assistant couldn't answer from RightCar's data.")
    cited_sections = serializers.ListField(child=serializers.CharField())
    blocked = serializers.BooleanField(help_text="True when the safety checks replaced the model's reply.")
    simulated = serializers.BooleanField(help_text="True when the answer came from the mock assistant.")
    prompt_version = serializers.CharField()


class AskView(APIView):
    throttle_scope = "assistant"

    @extend_schema(request=AssistantQuestionSerializer, responses=AssistantAnswerSerializer)
    def post(self, request):
        data = AssistantQuestionSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        deal = party = None
        if data.validated_data.get("deal_id"):
            deal = get_object_or_404(Deal, pk=data.validated_data["deal_id"], parties__user=request.user)
            party = get_object_or_404(DealParty, deal=deal, user=request.user)
        history = [Turn(role=turn["role"], text=turn["text"]) for turn in data.validated_data["history"]]
        answer = services.ask(question=data.validated_data["question"], history=history, deal=deal, party=party)
        return Response(AssistantAnswerSerializer(answer).data)
