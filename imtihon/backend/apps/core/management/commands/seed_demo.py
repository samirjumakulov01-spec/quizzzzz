"""Create categories, achievements and (optionally) demo accounts + a demo quiz.

    python manage.py seed_demo                    # categories + achievements only
    python manage.py seed_demo --with-users       # also demo users; passwords are generated and printed once
"""
import secrets

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.accounts.models import Role, User
from apps.questions.services import create_question
from apps.quizzes.models import Quiz, QuizCategory, QuizStatus, Visibility
from apps.quizzes.services import attach_questions_to_quiz
from apps.results.services import ensure_default_achievements
from apps.rounds.models import QuizRound

CATEGORIES = ["Mathematics", "Programming", "Science", "History", "Languages", "Geography", "General knowledge"]

DEMO_QUESTIONS = [
    ("Which keyword defines a function in Python?", ["def", "func", "function", "lambda"], 0, "Programming"),
    ("What does len([1, 2, 3]) return?", ["2", "3", "4", "Error"], 1, "Programming"),
    ("Which type is immutable?", ["list", "dict", "tuple", "set"], 2, "Programming"),
    ("What is 7 x 8?", ["54", "56", "58", "64"], 1, "Mathematics"),
    ("The square root of 144 is", ["11", "12", "13", "14"], 1, "Mathematics"),
    ("Water boils at 100 °C at sea level.", ["True", "False"], 0, "Science"),
    ("Which planet is closest to the Sun?", ["Venus", "Mercury", "Mars", "Earth"], 1, "Science"),
    ("The capital of Uzbekistan is", ["Samarkand", "Bukhara", "Tashkent", "Khiva"], 2, "Geography"),
]


class Command(BaseCommand):
    help = "Seed reference data (and optional demo users/quiz)."

    def add_arguments(self, parser):
        parser.add_argument("--with-users", action="store_true")

    @transaction.atomic
    def handle(self, *args, **opts):
        for name in CATEGORIES:
            QuizCategory.objects.get_or_create(name=name)
        ensure_default_achievements()
        self.stdout.write(self.style.SUCCESS("Categories and achievements ready."))
        if not opts["with_users"]:
            return
        accounts = [("admin@imtihon.local", "admin", Role.ADMIN), ("creator@imtihon.local", "creator", Role.CREATOR),
                    ("student@imtihon.local", "student", Role.STUDENT)]
        for email, username, role in accounts:
            if User.objects.filter(email=email).exists():
                self.stdout.write(f"{email} already exists - password unchanged.")
                continue
            password = secrets.token_urlsafe(12)
            user = User.objects.create_user(username=username, email=email, password=password, role=role,
                                            is_staff=role == Role.ADMIN, is_superuser=role == Role.ADMIN)
            self.stdout.write(f"{role:8} {email}  password: {password}")
        creator = User.objects.get(email="creator@imtihon.local")
        if not Quiz.objects.filter(owner=creator, title="IMTIHON demo quiz").exists():
            quiz = Quiz.objects.create(owner=creator, title="IMTIHON demo quiz", description="A short mixed demo quiz.",
                                       category=QuizCategory.objects.get(name="General knowledge"),
                                       visibility=Visibility.PUBLIC, status=QuizStatus.PUBLISHED, questions_per_attempt=5)
            rnd = QuizRound.objects.create(quiz=quiz, title="Round 1", order=1)
            questions = []
            for text, options, correct, topic in DEMO_QUESTIONS:
                questions.append(create_question(creator, {
                    "text": text, "topic": topic,
                    "options": [{"text": o, "is_correct": i == correct} for i, o in enumerate(options)],
                }))
            attach_questions_to_quiz(quiz, questions, round_obj=rnd)
            self.stdout.write(self.style.SUCCESS("Demo quiz created."))
