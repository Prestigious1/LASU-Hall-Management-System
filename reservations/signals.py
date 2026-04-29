from django.db.models.signals import post_save
from django.dispatch import receiver

from core.services import create_audit_log, notify_user
from reservations.models import DamageReport, Penalty, Reservation
from users.models import User


def _sync_user_block_status(user: User):
    unpaid = (
        DamageReport.objects.filter(user=user, is_paid=False, is_forgiven=False).exists()
        or Penalty.objects.filter(user=user, is_paid=False, is_forgiven=False).exists()
    )
    if user.is_blocked != unpaid:
        user.is_blocked = unpaid
        user.save(update_fields=["is_blocked"])


@receiver(post_save, sender=DamageReport)
def damage_report_sync_block(sender, instance: DamageReport, created: bool, **kwargs):
    _sync_user_block_status(instance.user)
    if created:
        notify_user(
            user=instance.user,
            title="Penalty Recorded",
            message=f"A penalty of ₦{instance.amount} was recorded. You may be blocked until it is cleared.",
        )
        create_audit_log(user=instance.user, action=f"Legacy penalty record created: ₦{instance.amount}", model_name="DamageReport")


@receiver(post_save, sender=Penalty)
def penalty_sync_block(sender, instance: Penalty, created: bool, **kwargs):
    _sync_user_block_status(instance.user)
    if created:
        notify_user(
            user=instance.user,
            title="Penalty Recorded",
            message=f"A penalty of ₦{instance.amount} ({instance.title}) was recorded. You may be blocked until it is cleared.",
        )
        create_audit_log(user=instance.user, action=f"Penalty created: ₦{instance.amount}", model_name="Penalty")


@receiver(post_save, sender=Reservation)
def reservation_updates(sender, instance: Reservation, created: bool, **kwargs):
    if created:
        notify_user(
            user=instance.user,
            title="Reservation Submitted",
            message=f"Reservation {instance.booking_reference} submitted for {instance.hall.name} on {instance.booking_date} ({instance.start_time}-{instance.end_time}).",
        )
        create_audit_log(user=instance.user, action="Reservation created", model_name="Reservation")
    else:
        # Basic status-change notification (best-effort)
        notify_user(
            user=instance.user,
            title="Reservation Updated",
            message=f"Reservation {instance.booking_reference} status is now {instance.status}.",
        )
        create_audit_log(user=instance.user, action=f"Reservation updated: {instance.status}", model_name="Reservation")

