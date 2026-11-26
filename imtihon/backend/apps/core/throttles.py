from rest_framework.throttling import AnonRateThrottle, UserRateThrottle


class AuthRateThrottle(AnonRateThrottle):
    """Per-IP limit on login/register/password-reset (applies to everyone)."""

    scope = "auth"

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}


class ImportRateThrottle(UserRateThrottle):
    scope = "import"


class AIRateThrottle(UserRateThrottle):
    scope = "ai"
