"""Container health check: GET /api/health/ on the local Daphne server."""
import json
import os
import sys
import urllib.request

host = (os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost").split(",")[0].strip() or "localhost").lstrip(".")
request = urllib.request.Request("http://127.0.0.1:8000/api/health/", headers={"Host": host, "X-Forwarded-Proto": "https"})
try:
    with urllib.request.urlopen(request, timeout=4) as resp:
        ok = resp.status == 200 and json.load(resp).get("status") == "ok"
except Exception as exc:  # noqa: BLE001
    print(exc)
    ok = False
sys.exit(0 if ok else 1)
