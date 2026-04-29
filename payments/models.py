from django.conf import settings
from django.db import models

from reservations.models import DamageReport, Penalty, Reservation


class PaymentStatus(models.TextChoices):
    PENDING = "PENDING", "Pending"
    PAID = "PAID", "Paid"
    FAILED = "FAILED", "Failed"


class PaymentMethod(models.TextChoices):
    CARD = "CARD", "Card"
    TRANSFER = "TRANSFER", "Transfer"


class PaymentProvider(models.TextChoices):
    PAYSTACK = "PAYSTACK", "Paystack"


class Payment(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    reservation = models.ForeignKey(Reservation, on_delete=models.CASCADE, related_name="payments")
    damage_report = models.ForeignKey(
        DamageReport,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="payments",
    )
    penalty = models.ForeignKey(
        Penalty,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="payments",
    )
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    status = models.CharField(max_length=10, choices=PaymentStatus.choices, default=PaymentStatus.PENDING)
    payment_method = models.CharField(max_length=10, choices=PaymentMethod.choices)
    provider = models.CharField(max_length=20, choices=PaymentProvider.choices, default=PaymentProvider.PAYSTACK)

    currency = models.CharField(max_length=3, default="NGN")
    paystack_reference = models.CharField(max_length=120, blank=True)
    paystack_access_code = models.CharField(max_length=120, blank=True)
    transaction_reference = models.CharField(max_length=80, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.reservation.booking_reference} - {self.amount} - {self.status}"
