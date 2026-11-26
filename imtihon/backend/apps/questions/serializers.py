from rest_framework import serializers

from apps.question_bank.models import QuestionBank

from .models import AnswerOption, Question, QuestionType


class AnswerOptionSerializer(serializers.ModelSerializer):
    id = serializers.IntegerField(required=False)

    class Meta:
        model = AnswerOption
        fields = ["id", "text", "is_correct", "order"]
        extra_kwargs = {"order": {"required": False}}


class PublicOptionSerializer(serializers.ModelSerializer):
    """Never includes ``is_correct``: used while an attempt is in progress."""

    class Meta:
        model = AnswerOption
        fields = ["id", "text"]


class QuestionSerializer(serializers.ModelSerializer):
    options = AnswerOptionSerializer(many=True)
    bank = serializers.PrimaryKeyRelatedField(queryset=QuestionBank.objects.none(), required=False, allow_null=True)
    usage_count = serializers.IntegerField(read_only=True, required=False)
    image = serializers.ImageField(read_only=True)

    class Meta:
        model = Question
        fields = [
            "id", "bank", "question_type", "text", "image", "image_url", "explanation", "difficulty", "points",
            "time_limit", "topic", "category", "tags", "source", "options", "usage_count", "created_at", "updated_at",
        ]
        read_only_fields = ["id", "source", "created_at", "updated_at", "usage_count", "image"]
        extra_kwargs = {
            "question_type": {"required": False},
            "time_limit": {"required": False, "allow_null": True},
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        request = self.context.get("request")
        if request and request.user.is_authenticated:
            self.fields["bank"].queryset = QuestionBank.objects.filter(owner=request.user)

    # Full validation happens in services.clean_question_data (shared with importers).
    def validate(self, attrs):
        if "question_type" in attrs and attrs["question_type"] not in QuestionType.values:
            raise serializers.ValidationError({"question_type": "Invalid type."})
        return attrs


class QuestionListSerializer(serializers.ModelSerializer):
    options = AnswerOptionSerializer(many=True, read_only=True)
    usage_count = serializers.IntegerField(read_only=True, required=False)

    class Meta:
        model = Question
        fields = [
            "id", "bank", "question_type", "text", "image", "image_url", "difficulty", "points", "time_limit",
            "topic", "tags", "source", "options", "usage_count", "explanation", "created_at",
        ]
