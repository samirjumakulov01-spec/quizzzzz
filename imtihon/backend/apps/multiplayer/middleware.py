"""JWT authentication for WebSockets (browsers cannot set headers on WS).

The access token is passed as ``?token=<jwt>`` or in the
``Sec-WebSocket-Protocol`` header as ``bearer, <jwt>``."""
from urllib.parse import parse_qs

from channels.db import database_sync_to_async
from django.contrib.auth.models import AnonymousUser


@database_sync_to_async
def _user_from_token(raw):
    from rest_framework_simplejwt.authentication import JWTAuthentication
    from rest_framework_simplejwt.exceptions import InvalidToken, TokenError

    auth = JWTAuthentication()
    try:
        validated = auth.get_validated_token(raw)
        user = auth.get_user(validated)
        return user if user.is_active else AnonymousUser()
    except (InvalidToken, TokenError, Exception):
        return AnonymousUser()


class JWTAuthMiddleware:
    def __init__(self, inner):
        self.inner = inner

    async def __call__(self, scope, receive, send):
        token = None
        query = parse_qs(scope.get("query_string", b"").decode())
        if query.get("token"):
            token = query["token"][0]
        else:
            for name, value in scope.get("headers", []):
                if name == b"sec-websocket-protocol":
                    parts = [p.strip() for p in value.decode().split(",")]
                    if len(parts) == 2 and parts[0].lower() == "bearer":
                        token = parts[1]
        scope = dict(scope)
        scope["user"] = await _user_from_token(token) if token else AnonymousUser()
        return await self.inner(scope, receive, send)
