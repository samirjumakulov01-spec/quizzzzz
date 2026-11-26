from django.db import connection
from django.conf import settings
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response


@api_view(["GET"])
@permission_classes([AllowAny])
@throttle_classes([])
def health(request):
    db_ok = True
    try:
        with connection.cursor() as cur:
            cur.execute("SELECT 1")
    except Exception:
        db_ok = False
    return Response(
        {
            "status": "ok" if db_ok else "degraded",
            "database": connection.vendor if db_ok else "unavailable",
            "redis_configured": bool(settings.REDIS_URL),
            "channel_layer": settings.CHANNEL_LAYERS["default"]["BACKEND"].rsplit(".", 1)[-1],
            "ai_configured": bool(settings.AI_PROVIDER and settings.AI_API_KEY),
        }
    )
