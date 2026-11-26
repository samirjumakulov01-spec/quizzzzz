import asyncio
import logging

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer
from django.utils import timezone

from apps.core.exceptions import DomainError

from . import services
from .models import MultiplayerParticipant, MultiplayerRoom, RoomStatus

logger = logging.getLogger(__name__)

# deadline watchers per room inside this process (idempotent DB check makes
# duplicates across processes harmless)
_TIMERS: dict[str, asyncio.Task] = {}


class RoomConsumer(AsyncJsonWebsocketConsumer):
    """Protocol (JSON):

    client -> server: {"type": "sync"} | {"type": "start"} | {"type": "next"} | {"type": "end_question"}
                      | {"type": "finish"} | {"type": "kick", "participant_id": n}
                      | {"type": "answer", "option_ids": [..]} | {"type": "ping"}
    server -> client: state | question | answer_ack | answer_progress | question_result | finished | error | pong
    """

    async def connect(self):
        self.user = self.scope.get("user")
        self.code = self.scope["url_route"]["kwargs"]["code"].upper()
        if not self.user or not self.user.is_authenticated:
            await self.close(code=4401)
            return
        try:
            self.room, self.participant = await self._membership()
        except DomainError:
            await self.close(code=4403)
            return
        self.group = f"room_{self.code}"
        await self.channel_layer.group_add(self.group, self.channel_name)
        await self.accept()
        await self._set_connected(True)
        await self.send_json({"type": "state", "state": await self._state()})
        await self._broadcast_state()
        await self._ensure_timer()

    async def disconnect(self, code):
        if hasattr(self, "group"):
            await self._set_connected(False)
            await self.channel_layer.group_discard(self.group, self.channel_name)
            await self._broadcast_state()

    # ------------------------------------------------------------------ inbound
    async def receive_json(self, content, **kwargs):
        kind = content.get("type")
        try:
            # membership is re-validated on every message (kicks take effect immediately)
            self.room, self.participant = await self._membership()
            if kind == "ping":
                await self.send_json({"type": "pong", "server_time": timezone.now().isoformat()})
            elif kind == "sync":
                await self.send_json({"type": "state", "state": await self._state()})
            elif kind == "start":
                await database_sync_to_async(services.start_game)(self.room, self.user)
                await self._announce_question()
            elif kind == "next":
                room = await database_sync_to_async(services.next_question)(self.room, self.user)
                if room.status == RoomStatus.FINISHED:
                    await self._announce_finished()
                else:
                    await self._announce_question()
            elif kind == "end_question":
                room, reveal = await database_sync_to_async(services.end_question)(self.room, user=self.user)
                if reveal:
                    await self._group({"type": "question_result", "result": reveal})
            elif kind == "finish":
                await database_sync_to_async(services.finish_game)(self.room, self.user)
                await self._announce_finished()
            elif kind == "kick":
                pid = int(content.get("participant_id", 0))
                await database_sync_to_async(services.kick)(self.room, self.user, pid)
                await self._group({"type": "kicked", "participant_id": pid})
                await self._broadcast_state()
            elif kind == "answer":
                option_ids = [int(i) for i in (content.get("option_ids") or [])][:10]
                answer, answered, total = await database_sync_to_async(services.submit)(self.room, self.user, option_ids)
                # no correctness revealed until the question closes
                await self.send_json({"type": "answer_ack", "accepted": True, "is_late": answer.is_late})
                await self._group({"type": "answer_progress", "answered": answered, "total": total})
                if answered >= total:
                    room, reveal = await database_sync_to_async(services.end_question)(self.room, force=True)
                    if reveal:
                        await self._group({"type": "question_result", "result": reveal})
            else:
                await self.send_json({"type": "error", "code": "unknown_type", "detail": "Unknown message type."})
        except DomainError as exc:
            await self.send_json({"type": "error", "code": exc.code, "detail": str(exc.message)})
            if exc.code in ("not_member", "kicked"):
                await self.close(code=4403)
        except (TypeError, ValueError):
            await self.send_json({"type": "error", "code": "bad_request", "detail": "Malformed message."})

    # ------------------------------------------------------------------ group events
    async def room_event(self, event):
        payload = event["payload"]
        if payload.get("type") == "kicked" and self.participant and payload.get("participant_id") == self.participant.id:
            await self.send_json(payload)
            await self.close(code=4403)
            return
        if payload.get("type") == "state_changed":
            await self.send_json({"type": "state", "state": await self._state()})
            return
        await self.send_json(payload)

    async def _group(self, payload):
        await self.channel_layer.group_send(self.group, {"type": "room.event", "payload": payload})

    async def _broadcast_state(self):
        await self._group({"type": "state_changed"})

    async def _announce_question(self):
        room = await database_sync_to_async(MultiplayerRoom.objects.get)(pk=self.room.pk)
        question = await database_sync_to_async(services.question_payload)(room)
        await self._group({"type": "question", "question": question})
        await self._broadcast_state()
        await self._ensure_timer()

    async def _announce_finished(self):
        room = await database_sync_to_async(MultiplayerRoom.objects.get)(pk=self.room.pk)
        board = await database_sync_to_async(services.leaderboard)(room)
        await self._group({"type": "finished", "leaderboard": board})
        await self._broadcast_state()

    # ------------------------------------------------------------------ server-side timer
    async def _ensure_timer(self):
        room = await database_sync_to_async(MultiplayerRoom.objects.get)(pk=self.room.pk)
        if room.status != RoomStatus.QUESTION or not room.question_deadline:
            return
        key = f"{room.code}:{room.current_index}"
        if key in _TIMERS and not _TIMERS[key].done():
            return
        _TIMERS[key] = asyncio.ensure_future(self._deadline_watch(room.pk, room.current_index, room.question_deadline, key))

    async def _deadline_watch(self, room_pk, index, deadline, key):
        try:
            await asyncio.sleep(max(0.0, (deadline - timezone.now()).total_seconds()) + 0.25)
            room = await database_sync_to_async(MultiplayerRoom.objects.get)(pk=room_pk)
            if room.status == RoomStatus.QUESTION and room.current_index == index:
                room, reveal = await database_sync_to_async(services.end_question)(room)
                if reveal:
                    await self.channel_layer.group_send(
                        f"room_{room.code}", {"type": "room.event", "payload": {"type": "question_result", "result": reveal}}
                    )
                    await self.channel_layer.group_send(
                        f"room_{room.code}", {"type": "room.event", "payload": {"type": "state_changed"}}
                    )
        except Exception:  # pragma: no cover
            logger.exception("deadline watcher failed")
        finally:
            _TIMERS.pop(key, None)

    # ------------------------------------------------------------------ db helpers
    @database_sync_to_async
    def _membership(self):
        return services.get_room_for_member(self.user, self.code)

    @database_sync_to_async
    def _state(self):
        room = MultiplayerRoom.objects.select_related("quiz", "host").get(pk=self.room.pk)
        return services.room_state(room, for_user=self.user)

    @database_sync_to_async
    def _set_connected(self, value):
        if self.participant:
            MultiplayerParticipant.objects.filter(pk=self.participant.pk).update(is_connected=value)
