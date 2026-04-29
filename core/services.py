from __future__ import annotations

from typing import Optional

from django.conf import settings
from django.core.mail import send_mail
from django.utils.html import strip_tags

from core.models import AuditLog
from notifications.models import Notification


def create_audit_log(*, user, action: str, model_name: str) -> AuditLog:
    return AuditLog.objects.create(user=user if getattr(user, "is_authenticated", False) else None, action=action, model_name=model_name)


def notify_user(*, user, title: str, message: str) -> Optional[Notification]:
    if user is None:
        return None
    return Notification.objects.create(user=user, title=title, message=message)


def email_user(*, user, subject: str, message: str, html_message: str | None = None) -> bool:
    if user is None or not getattr(user, "email", None):
        return False
    from_email = getattr(settings, "DEFAULT_FROM_EMAIL", None) or "no-reply@example.com"
    send_mail(
        subject,
        strip_tags(html_message) if html_message else message,
        from_email,
        [user.email],
        fail_silently=True,
        html_message=html_message,
    )
    return True


def notify_and_email(*, user, title: str, message: str) -> Optional[Notification]:
    n = notify_user(user=user, title=title, message=message)
    email_user(user=user, subject=title, message=message)
    return n

