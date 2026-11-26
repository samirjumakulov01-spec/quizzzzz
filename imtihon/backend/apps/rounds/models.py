from django.db import models

from apps.core.models import TimeStampedModel


class QuizRound(TimeStampedModel):
    quiz = models.ForeignKey("quizzes.Quiz", on_delete=models.CASCADE, related_name="rounds")
    title = models.CharField(max_length=150)
    description = models.CharField(max_length=500, blank=True)
    order = models.PositiveIntegerField(default=0)
    time_limit = models.PositiveIntegerField(null=True, blank=True, help_text="Optional default seconds per question")

    class Meta:
        ordering = ["order", "id"]
        indexes = [models.Index(fields=["quiz", "order"])]

    def __str__(self):
        return f"{self.quiz_id}: {self.title}"
