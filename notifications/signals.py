from django.db.models.signals import post_save
from django.dispatch import receiver

from notifications.models import BroadcastMessage, Notification
from users.models import User


@receiver(post_save, sender=BroadcastMessage)
def broadcast_message_create_notifications(sender, instance: BroadcastMessage, created: bool, **kwargs):
    if not created:
        return

    qs = User.objects.all()
    if instance.target_role:
        qs = qs.filter(role=instance.target_role)

    notifications = [
        Notification(user=u, title=instance.title, message=instance.message)
        for u in qs.iterator()
    ]
    Notification.objects.bulk_create(notifications, batch_size=500)

