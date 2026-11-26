"""Multiplayer: REST permissions + a full WebSocket game through Channels
(InMemoryChannelLayer in tests; Redis in production)."""
import pytest
from asgiref.sync import async_to_sync
from channels.testing import WebsocketCommunicator
from rest_framework_simplejwt.tokens import AccessToken

from apps.multiplayer.models import MultiplayerRoom, RoomStatus
from apps.results.models import QuizResult

from .conftest import make_quiz, make_user

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture(autouse=True)
def _in_memory_layer(settings):
    settings.CHANNEL_LAYERS = {"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}}


def ws(user, code):
    from config.asgi import application

    token = str(AccessToken.for_user(user)) if user else "invalid"
    return WebsocketCommunicator(application, f"/ws/multiplayer/{code}/?token={token}",
                                 headers=[(b"origin", b"http://localhost")])


def test_rest_create_join_and_membership(api, creator, student):
    quiz = make_quiz(creator, 5)
    room = api(creator).post("/api/multiplayer/rooms/", {"quiz": quiz.id, "question_count": 3}, format="json")
    assert room.status_code == 201
    code = room.data["code"]
    outsider = make_user()
    assert api(outsider).get(f"/api/multiplayer/rooms/{code}/").status_code == 403
    joined = api(student).post("/api/multiplayer/rooms/join/", {"code": code.lower(), "nickname": "Ali"}, format="json")
    assert joined.status_code == 200 and joined.data["me"]["nickname"] == "Ali"
    assert api(student).get(f"/api/multiplayer/rooms/{code}/").status_code == 200
    assert api(student).post("/api/multiplayer/rooms/join/", {"code": "ZZZZZZ"}, format="json").status_code == 404


def test_cannot_host_private_quiz_of_someone_else(api, creator):
    from apps.quizzes.models import Visibility

    private = make_quiz(make_user("creator"), 3, visibility=Visibility.PRIVATE)
    assert api(creator).post("/api/multiplayer/rooms/", {"quiz": private.id}, format="json").status_code == 404


def test_join_closed_after_start(api, creator, student):
    from apps.multiplayer import services

    quiz = make_quiz(creator, 2)
    room = services.create_room(creator, quiz.id)
    services.join_room(student, room.code)
    services.start_game(room, creator)
    late = make_user()
    assert api(late).post("/api/multiplayer/rooms/join/", {"code": room.code}, format="json").status_code == 409


def test_websocket_rejects_anonymous_and_non_members(creator):
    from apps.multiplayer import services

    quiz = make_quiz(creator, 2)
    room = services.create_room(creator, quiz.id)

    async def run():
        anon = ws(None, room.code)
        connected, code = await anon.connect()
        assert not connected
        outsider = ws(await _user(), room.code)
        connected, code = await outsider.connect()
        assert not connected and code == 4403

    from channels.db import database_sync_to_async

    _user = database_sync_to_async(make_user)
    async_to_sync(run)()


def test_full_websocket_game(creator):
    from channels.db import database_sync_to_async

    from apps.multiplayer import services

    quiz = make_quiz(creator, 2)  # option 0 correct
    room = services.create_room(creator, quiz.id, question_count=2)
    p1, p2 = make_user(), make_user()
    services.join_room(p1, room.code, nickname="one")
    services.join_room(p2, room.code, nickname="two")

    async def recv_until(comm, kind, limit=20):
        for _ in range(limit):
            msg = await comm.receive_json_from(timeout=5)
            if msg["type"] == kind:
                return msg
        raise AssertionError(f"no {kind}")

    async def run():
        host, a, b = ws(creator, room.code), ws(p1, room.code), ws(p2, room.code)
        for comm in (host, a, b):
            ok, _ = await comm.connect()
            assert ok
            state = await recv_until(comm, "state")
            assert state["state"]["code"] == room.code

        # participants cannot control the game
        await a.send_json_to({"type": "start"})
        err = await recv_until(a, "error")
        assert err["code"] == "not_host"

        await host.send_json_to({"type": "start"})
        for idx in range(2):
            q_a = await recv_until(a, "question")
            q_b = await recv_until(b, "question")
            assert q_a["question"]["index"] == idx and q_a["question"] == q_b["question"]  # synchronized
            assert "is_correct" not in str(q_a)
            opts = q_a["question"]["options"]
            correct = await database_sync_to_async(
                lambda: room.quiz.quiz_questions.get(question__text=q_a["question"]["text"]).question.options.get(is_correct=True).id
            )()
            wrong = next(o["id"] for o in opts if o["id"] != correct)
            await a.send_json_to({"type": "answer", "option_ids": [correct]})
            assert (await recv_until(a, "answer_ack"))["accepted"]
            await b.send_json_to({"type": "answer", "option_ids": [wrong]})
            result = await recv_until(host, "question_result")  # all answered -> closes early
            assert result["result"]["correct_option_ids"] == [correct]
            board = result["result"]["leaderboard"]
            assert board[0]["nickname"] == "one" and board[0]["score"] > 0 and board[1]["score"] == 0
            await host.send_json_to({"type": "next"})
        finished = await recv_until(b, "finished")
        assert finished["leaderboard"][0]["nickname"] == "one"
        for comm in (host, a, b):
            await comm.disconnect()

    async_to_sync(run)()
    room.refresh_from_db()
    assert room.status == RoomStatus.FINISHED
    assert QuizResult.objects.filter(attempt__room=room).count() == 2
    winner = QuizResult.objects.get(attempt__room=room, user=p1)
    assert winner.correct_count == 2 and float(winner.percentage) == 100.0


def test_kicked_participant_loses_access(api, creator, student):
    from apps.multiplayer import services

    quiz = make_quiz(creator, 2)
    room = services.create_room(creator, quiz.id)
    _, participant = services.join_room(student, room.code)
    services.kick(room, creator, participant.id)
    assert api(student).get(f"/api/multiplayer/rooms/{room.code}/").status_code == 403
    assert api(student).post("/api/multiplayer/rooms/join/", {"code": room.code}, format="json").status_code == 403
    assert MultiplayerRoom.objects.get(pk=room.pk).participants.filter(is_kicked=True).count() == 1
