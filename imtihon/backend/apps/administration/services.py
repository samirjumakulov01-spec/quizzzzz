import logging

from apps.core.utils import client_ip

logger = logging.getLogger("imtihon.activity")


def log_activity(actor, action, target=None, request=None, **metadata):
    """Record an audit entry. Never raises: auditing must not break requests."""
    from .models import ActivityLog

    try:
        ActivityLog.objects.create(
            actor=actor if getattr(actor, "pk", None) else None,
            action=action,
            target_type=target._meta.label_lower if target is not None else "",
            target_id=str(target.pk) if target is not None else "",
            metadata=metadata,
            ip_address=client_ip(request),
        )
    except Exception:  # pragma: no cover - defensive
        logger.exception("Failed to write activity log for %s", action)
