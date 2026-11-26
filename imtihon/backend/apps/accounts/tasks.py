from celery import shared_task
from django.core.mail import send_mail


@shared_task
def send_password_reset_email(user_id):
    from .models import User
    from .services import build_password_reset_link

    user = User.objects.filter(pk=user_id).first()
    if not user:
        return
    link, _uid, _token = build_password_reset_link(user)
    send_mail(
        subject="IMTIHON password reset",
        message=(
            "Open this link to choose a new password:\n\n"
            f"{link}\n\nIf you did not request this, you can ignore this e-mail."
        ),
        from_email=None,
        recipient_list=[user.email],
    )
