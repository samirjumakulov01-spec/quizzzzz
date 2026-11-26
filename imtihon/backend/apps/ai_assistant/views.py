from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.administration.services import log_activity
from apps.core.permissions import IsCreator
from apps.core.throttles import AIRateThrottle

from . import services
from .providers import AIProviderError, configuration_status

LANGS = ["uz", "en", "ru", "tr", "ar", "fr", "de"]


class GenerateSerializer(serializers.Serializer):
    topic = serializers.CharField(required=False, allow_blank=True, max_length=300)
    text = serializers.CharField(required=False, allow_blank=True, max_length=20000)
    count = serializers.IntegerField(min_value=1, max_value=20, default=5)
    language = serializers.ChoiceField(choices=LANGS, default="en")
    difficulty = serializers.ChoiceField(choices=["easy", "medium", "hard"], required=False, allow_null=True)
    question_type = serializers.ChoiceField(choices=["single", "multiple", "true_false"], required=False, allow_null=True)

    def validate(self, attrs):
        if not (attrs.get("topic") or "").strip() and not (attrs.get("text") or "").strip():
            raise serializers.ValidationError("Provide a topic or source text.")
        return attrs


class StatusView(APIView):
    permission_classes = [IsCreator]

    def get(self, request):
        return Response(configuration_status())


class _AIView(APIView):
    permission_classes = [IsCreator]
    throttle_classes = [AIRateThrottle]

    def run(self, fn):
        try:
            return Response(fn())
        except AIProviderError as exc:
            return Response({"detail": str(exc), "code": "ai_error", **configuration_status()}, status=502)


class GenerateView(_AIView):
    def post(self, request):
        s = GenerateSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        log_activity(request.user, "ai.generate", request=request, count=d["count"])
        return self.run(lambda: services.generate(
            topic=d.get("topic", ""), source_text=d.get("text", ""), count=d["count"], language=d["language"],
            difficulty=d.get("difficulty"), question_type=d.get("question_type"),
        ))


class SuggestView(_AIView):
    def post(self, request):
        question = request.data.get("question") or {}
        if not isinstance(question, dict):
            return Response({"detail": "question must be an object."}, status=400)
        return self.run(lambda: services.suggest(question, language=request.data.get("language", "en")))


class ReviewView(_AIView):
    def post(self, request):
        questions = request.data.get("questions") or []
        if not isinstance(questions, list):
            return Response({"detail": "questions must be a list."}, status=400)
        return self.run(lambda: services.review(questions, language=request.data.get("language", "en")))
