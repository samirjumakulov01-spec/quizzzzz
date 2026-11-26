from django.conf import settings


def client_ip(request):
    """Real client IP. Only the last NUM_PROXIES entries of X-Forwarded-For are
    trusted (they were added by our own proxies); earlier entries can be forged."""
    if request is None:
        return None
    remote = request.META.get("REMOTE_ADDR")
    num_proxies = settings.REST_FRAMEWORK.get("NUM_PROXIES")
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
    if not num_proxies or not forwarded:
        return remote
    addrs = [a.strip() for a in forwarded.split(",") if a.strip()]
    return addrs[-min(num_proxies, len(addrs))] if addrs else remote
