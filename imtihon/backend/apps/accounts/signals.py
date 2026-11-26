from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import User, UserPreference, UserProfile


@receiver(post_save, sender=User)
def create_user_related(sender, instance, created, **kwargs):
    if created:
        UserProfile.objects.get_or_create(user=instance)
        UserPreference.objects.get_or_create(user=instance)
