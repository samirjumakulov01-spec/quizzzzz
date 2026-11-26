from django.conf import settings
from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from . import services
from .models import MultiplayerRoom


class CreateRoomSerializer(serializers.Serializer):
    quiz = serializers.IntegerField()
    question_count = serializers.IntegerField(
        required=False, allow_null=True, min_value=1, max_value=settings.IMTIHON["MAX_QUESTIONS_PER_ATTEMPT"]
    )
    max_participants = serializers.IntegerField(required=False, min_value=2, max_value=200, default=50)
    host_plays = serializers.BooleanField(default=False)


class JoinRoomSerializer(serializers.Serializer):
    code = serializers.CharField(max_length=8)
    nickname = serializers.CharField(max_length=40, required=False, allow_blank=True)


class RoomListCreateView(APIView):
    def get(self, request):
        rooms = MultiplayerRoom.objects.filter(host=request.user).select_related("quiz", "host")[:50]
        return Response([
            {"code": r.code, "status": r.status, "quiz": r.quiz.title, "created_at": r.created_at,
             "participants": r.participants.count()}
            for r in rooms
        ])

    def post(self, request):
        s = CreateRoomSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        room = services.create_room(
            request.user, s.validated_data["quiz"], question_count=s.validated_data.get("question_count"),
            max_participants=s.validated_data["max_participants"], host_plays=s.validated_data["host_plays"],
        )
        return Response(services.room_state(room, for_user=request.user), status=status.HTTP_201_CREATED)


class JoinRoomView(APIView):
    def post(self, request):
        s = JoinRoomSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        room, _participant = services.join_room(request.user, s.validated_data["code"], nickname=s.validated_data.get("nickname"))
        return Response(services.room_state(room, for_user=request.user))


class RoomDetailView(APIView):
    def get(self, request, code):
        room, _participant = services.get_room_for_member(request.user, code)
        return Response(services.room_state(room, for_user=request.user))
