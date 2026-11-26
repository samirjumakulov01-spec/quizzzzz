from rest_framework import serializers

from apps.questions.serializers import AnswerOptionSerializer

from .models import MAX_PER_ATTEMPT, Quiz, QuizAssignment, QuizCategory, QuizQuestion


class QuizCategorySerializer(serializers.ModelSerializer):
    quiz_count = serializers.IntegerField(read_only=True, required=False)

    class Meta:
        model = QuizCategory
        fields = ["id", "name", "slug", "description", "icon", "is_active", "quiz_count"]
        read_only_fields = ["id", "quiz_count"]
        extra_kwargs = {"slug": {"required": False}}


class OwnerMiniSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    username = serializers.CharField()


class QuizSerializer(serializers.ModelSerializer):
    owner = OwnerMiniSerializer(read_only=True)
    category_name = serializers.CharField(source="category.name", read_only=True, default=None)
    question_count = serializers.IntegerField(read_only=True, required=False)
    round_count = serializers.IntegerField(read_only=True, required=False)
    attempt_count = serializers.IntegerField(read_only=True, required=False)
    is_owner = serializers.SerializerMethodField()

    class Meta:
        model = Quiz
        fields = [
            "id", "owner", "title", "description", "category", "category_name", "cover_image", "visibility", "status",
            "moderation_status", "moderation_note", "language", "default_question_time", "questions_per_attempt",
            "shuffle_questions", "shuffle_options", "show_answers_after", "pass_percentage", "published_at", "tags",
            "question_count", "round_count", "attempt_count", "is_owner", "created_at", "updated_at",
        ]
        read_only_fields = [
            "id", "owner", "status", "moderation_status", "moderation_note", "published_at", "cover_image",
            "question_count", "round_count", "attempt_count", "created_at", "updated_at",
        ]

    def get_is_owner(self, obj):
        request = self.context.get("request")
        return bool(request and obj.owner_id == request.user.id)

    def validate_questions_per_attempt(self, value):
        if not 1 <= value <= MAX_PER_ATTEMPT:
            raise serializers.ValidationError(f"Must be between 1 and {MAX_PER_ATTEMPT}.")
        return value

    def validate_tags(self, value):
        if not isinstance(value, list):
            raise serializers.ValidationError("Tags must be a list.")
        return [str(t)[:40] for t in value][:20]


class QuizQuestionSerializer(serializers.ModelSerializer):
    """Editor view of a question inside a quiz (owner only - includes answers)."""

    question_id = serializers.IntegerField(source="question.id", read_only=True)
    text = serializers.CharField(source="question.text", read_only=True)
    question_type = serializers.CharField(source="question.question_type", read_only=True)
    difficulty = serializers.CharField(source="question.difficulty", read_only=True)
    points = serializers.IntegerField(source="question.points", read_only=True)
    time_limit = serializers.IntegerField(source="question.time_limit", read_only=True, allow_null=True)
    explanation = serializers.CharField(source="question.explanation", read_only=True)
    topic = serializers.CharField(source="question.topic", read_only=True)
    image = serializers.ImageField(source="question.image", read_only=True)
    image_url = serializers.CharField(source="question.image_url", read_only=True)
    tags = serializers.JSONField(source="question.tags", read_only=True)
    options = AnswerOptionSerializer(source="question.options", many=True, read_only=True)
    effective_points = serializers.IntegerField(read_only=True)
    effective_time_limit = serializers.IntegerField(read_only=True)

    class Meta:
        model = QuizQuestion
        fields = [
            "id", "question_id", "round", "order", "points_override", "time_limit_override", "text", "question_type",
            "difficulty", "points", "time_limit", "explanation", "topic", "image", "image_url", "tags", "options",
            "effective_points", "effective_time_limit",
        ]


class QuizQuestionUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = QuizQuestion
        fields = ["points_override", "time_limit_override"]


class AddQuestionsSerializer(serializers.Serializer):
    question_ids = serializers.ListField(child=serializers.IntegerField(), min_length=1, max_length=5000)
    round = serializers.IntegerField(required=False, allow_null=True)


class ReorderSerializer(serializers.Serializer):
    ids = serializers.ListField(child=serializers.IntegerField(), min_length=1)


class MoveQuestionSerializer(serializers.Serializer):
    link_id = serializers.IntegerField()
    round = serializers.IntegerField(required=False, allow_null=True)
    position = serializers.IntegerField(required=False, min_value=0)


class QuizAssignmentSerializer(serializers.ModelSerializer):
    student_email = serializers.EmailField(source="student.email", read_only=True)
    quiz_title = serializers.CharField(source="quiz.title", read_only=True)

    class Meta:
        model = QuizAssignment
        fields = ["id", "quiz", "quiz_title", "student", "student_email", "due_at", "note", "created_at"]
        read_only_fields = ["id", "quiz", "student", "created_at"]


class AssignSerializer(serializers.Serializer):
    emails = serializers.ListField(child=serializers.EmailField(), min_length=1, max_length=500)
    due_at = serializers.DateTimeField(required=False, allow_null=True)
    note = serializers.CharField(required=False, allow_blank=True, max_length=255)
