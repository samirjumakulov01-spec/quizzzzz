from rest_framework import serializers

from apps.questions.models import Question

from .models import QuestionBank, QuestionCollection


class QuestionBankSerializer(serializers.ModelSerializer):
    question_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = QuestionBank
        fields = ["id", "name", "description", "is_default", "question_count", "created_at", "updated_at"]
        read_only_fields = ["id", "is_default", "question_count", "created_at", "updated_at"]

    def validate_name(self, value):
        user = self.context["request"].user
        qs = QuestionBank.objects.filter(owner=user, name__iexact=value)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("A bank with this name already exists.")
        return value


class QuestionCollectionSerializer(serializers.ModelSerializer):
    question_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = QuestionCollection
        fields = ["id", "name", "description", "color", "question_count", "created_at", "updated_at"]
        read_only_fields = ["id", "question_count", "created_at", "updated_at"]

    def validate_name(self, value):
        user = self.context["request"].user
        qs = QuestionCollection.objects.filter(owner=user, name__iexact=value)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("A collection with this name already exists.")
        return value


class QuestionIdsSerializer(serializers.Serializer):
    question_ids = serializers.ListField(child=serializers.IntegerField(), min_length=1, max_length=5000)

    def validate_question_ids(self, ids):
        user = self.context["request"].user
        owned = set(Question.objects.filter(owner=user, id__in=ids).values_list("id", flat=True))
        missing = set(ids) - owned
        if missing:
            raise serializers.ValidationError(f"Unknown or foreign question ids: {sorted(missing)[:10]}")
        return list(dict.fromkeys(ids))


class ImportCommitSerializer(serializers.Serializer):
    rows = serializers.ListField(child=serializers.DictField(), min_length=1, max_length=10000)
    bank = serializers.IntegerField(required=False, allow_null=True)
    quiz = serializers.IntegerField(required=False, allow_null=True)
    round = serializers.IntegerField(required=False, allow_null=True)
    skip_duplicates = serializers.BooleanField(default=True)
    source = serializers.ChoiceField(choices=["csv", "json", "ai", "manual"], default="csv")
