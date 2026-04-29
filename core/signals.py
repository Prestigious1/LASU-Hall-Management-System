from django.db.models.signals import post_save
from django.dispatch import receiver

from core.models import ContactMessage
from core.services import email_user
from users.models import User


@receiver(post_save, sender=ContactMessage)
def contact_reply_email(sender, instance: ContactMessage, created: bool, **kwargs):
    """
    When admin adds a reply in admin panel, email the contact address.
    """
    if created or not instance.admin_reply:
        return
    # Best-effort email to external contact address.
    user = User(email=instance.email)
    email_user(
        user=user,
        subject=f"Re: {instance.subject}",
        message=instance.admin_reply,
    )

