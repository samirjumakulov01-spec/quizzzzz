from rest_framework import serializers

from apps.quizzes.models import Quiz

from .models import QuizRound


class QuizRoundSerializer(serializers.ModelSerializer):
    question_count = serializers.IntegerField(read_only=True, required=False)
    quiz = serializers.PrimaryKeyRelatedField(queryset=Quiz.objects.none())

    class Meta:
        model = QuizRound
        fields = ["id", "quiz", "title", "description", "order", "time_limit", "question_count", "created_at", "updated_at"]
        read_only_fields = ["id", "question_count", "created_at", "updated_at"]
        extra_kwargs = {"order": {"required": False}}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        request = self.context.get("request")
        if request and request.user.is_authenticated:
            qs = Quiz.objects.all() if request.user.is_admin_role else Quiz.objects.filter(owner=request.user)
            self.fields["quiz"].queryset = qs

    def validate_time_limit(self, value):
        if value is not None and not 5 <= value <= 3600:
            raise serializers.ValidationError("Must be between 5 and 3600 seconds.")
        return value

    def validate(self, attrs):
        if self.instance and "quiz" in attrs and attrs["quiz"].pk != self.instance.quiz_id:
            raise serializers.ValidationError({"quiz": "A round cannot be moved to another quiz."})
        return attrs
