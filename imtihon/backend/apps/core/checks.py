"""Production readiness checks. Run with:  python manage.py check --deploy

They complement Django's own --deploy checks with IMTIHON-specific rules."""
from django.conf import settings
from django.core.checks import Error, Tags, Warning, register


@register(Tags.security, deploy=True)
def imtihon_deploy_checks(app_configs, **kwargs):
    issues = []
    if settings.DATABASES["default"]["ENGINE"].endswith("sqlite3"):
        issues.append(Error("SQLite is not suitable for production.", hint="Set DB_ENGINE=postgresql.", id="imtihon.E001"))
    if settings.DATABASES["default"]["ENGINE"].endswith("postgresql") and not settings.DATABASES["default"].get("PASSWORD"):
        issues.append(Warning("POSTGRES_PASSWORD is empty.", id="imtihon.W001"))
    if not settings.REDIS_URL:
        issues.append(Error(
            "REDIS_URL is not set: multiplayer only works inside one process, throttling is per-process "
            "and Celery tasks run inline.", hint="Set REDIS_URL=redis://...", id="imtihon.E002"))
    if settings.EMAIL_BACKEND.endswith("console.EmailBackend"):
        issues.append(Warning("E-mails (password reset) are only printed to the log.",
                              hint="Configure SMTP: EMAIL_BACKEND, EMAIL_HOST, ...", id="imtihon.W002"))
    if not settings.FRONTEND_URL.startswith("https://"):
        issues.append(Warning("FRONTEND_URL is not https:// - password reset links will be insecure.", id="imtihon.W003"))
    insecure = [o for o in settings.CORS_ALLOWED_ORIGINS + settings.CSRF_TRUSTED_ORIGINS
                if o.startswith("http://") and "localhost" not in o and "127.0.0.1" not in o]
    if insecure:
        issues.append(Warning(f"Non-HTTPS origins allowed: {insecure}", id="imtihon.W004"))
    if any(h in ("*", "testserver") for h in settings.ALLOWED_HOSTS):
        issues.append(Warning("ALLOWED_HOSTS contains '*' or 'testserver'.", id="imtihon.W005"))
    if settings.ADMIN_URL == "django-admin/":
        issues.append(Warning("Django admin uses the default URL.", hint="Set DJANGO_ADMIN_URL to a hard-to-guess path.",
                              id="imtihon.W006"))
    if settings.REST_FRAMEWORK.get("NUM_PROXIES") is None:
        issues.append(Warning("NUM_PROXIES is not set: behind a proxy every client shares the proxy IP for rate limiting.",
                              hint="Set NUM_PROXIES to the number of reverse proxies in front of Django.", id="imtihon.W007"))
    return issues
