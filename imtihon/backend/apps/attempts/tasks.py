from celery import shared_task


@shared_task
def expire_stale_attempts():
    from .services import expire_stale

    return expire_stale()
