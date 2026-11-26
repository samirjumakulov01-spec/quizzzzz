from django.conf import settings
from django.utils import timezone
from rest_framework import serializers

from .models import AttemptQuestion, QuizAttempt


class StartAttemptSerializer(serializers.Serializer):
    quiz = serializers.IntegerField()
    # Validated again in the service layer; >20 is always rejected.
    question_count = serializers.IntegerField(
        required=False, allow_null=True, min_value=1, max_value=settings.IMTIHON["MAX_QUESTIONS_PER_ATTEMPT"]
    )
    round = serializers.IntegerField(required=False, allow_null=True)


class AnswerSerializer(serializers.Serializer):
    attempt_question = serializers.IntegerField()
    option_ids = serializers.ListField(child=serializers.IntegerField(), required=False, max_length=10)
    skip = serializers.BooleanField(default=False)


class QuizAttemptSerializer(serializers.ModelSerializer):
    quiz_title = serializers.CharField(source="quiz.title", read_only=True)
    answered_count = serializers.SerializerMethodField()
    result_id = serializers.SerializerMethodField()

    class Meta:
        model = QuizAttempt
        fields = [
            "id", "quiz", "quiz_title", "mode", "status", "question_count", "current_index", "started_at", "expires_at",
            "completed_at", "score", "max_score", "answered_count", "result_id",
        ]

    def get_answered_count(self, obj):
        return obj.answers.count()

    def get_result_id(self, obj):
        result = getattr(obj, "result", None)
        return result.id if result else None


def serialize_live_question(aq, attempt):
    """Question payload for an in-progress attempt: NO correctness information."""
    options = {o.id: o for o in aq.question.options.all()}
    order = [i for i in aq.option_order if i in options] + [i for i in options if i not in aq.option_order]
    remaining = max(0.0, (aq.deadline - timezone.now()).total_seconds()) if aq.deadline else aq.time_limit
    image = aq.question.image.url if aq.question.image else aq.question.image_url
    return {
        "attempt_question": aq.id,
        "index": aq.order,
        "total": attempt.question_count,
        "text": aq.question.text,
        "question_type": aq.question.question_type,
        "image": image or None,
        "points": aq.points,
        "time_limit": aq.time_limit,
        "remaining_seconds": round(remaining, 2),
        "deadline": aq.deadline.isoformat() if aq.deadline else None,
        "options": [{"id": options[i].id, "text": options[i].text} for i in order],
    }


class ReviewItemSerializer(serializers.ModelSerializer):
    text = serializers.CharField(source="question.text")
    question_type = serializers.CharField(source="question.question_type")
    explanation = serializers.CharField(source="question.explanation")
    options = serializers.SerializerMethodField()
    selected = serializers.SerializerMethodField()
    is_correct = serializers.SerializerMethodField()
    points_awarded = serializers.SerializerMethodField()
    status = serializers.SerializerMethodField()

    class Meta:
        model = AttemptQuestion
        fields = ["id", "order", "text", "question_type", "explanation", "points", "options", "selected",
                  "is_correct", "points_awarded", "status"]

    def _answer(self, obj):
        return getattr(obj, "answer", None)

    def get_options(self, obj):
        return [{"id": o.id, "text": o.text, "is_correct": o.is_correct} for o in obj.question.options.all()]

    def get_selected(self, obj):
        a = self._answer(obj)
        return [o.id for o in a.selected_options.all()] if a else []

    def get_is_correct(self, obj):
        a = self._answer(obj)
        return bool(a and a.is_correct)

    def get_points_awarded(self, obj):
        a = self._answer(obj)
        return a.points_awarded if a else 0

    def get_status(self, obj):
        a = self._answer(obj)
        if a is None or a.is_skipped:
            return "unanswered"
        return "correct" if a.is_correct else "incorrect"
