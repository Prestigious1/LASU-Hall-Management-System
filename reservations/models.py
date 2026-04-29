import math
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from hall.models import Facility, Hall


class ReservationStatus(models.TextChoices):
    PENDING = "PENDING", "Pending"
    APPROVED = "APPROVED", "Approved"
    REJECTED = "REJECTED", "Rejected"
    CANCELLED = "CANCELLED", "Cancelled"
    COMPLETED = "COMPLETED", "Completed"


class ReservationPurpose(models.TextChoices):
    LECTURE = "LECTURE", "Lecture"
    EXAM = "EXAM", "Exam"
    EVENT = "EVENT", "Event"
    MEETING = "MEETING", "Meeting"


class DurationType(models.TextChoices):
    MINUTE = "MINUTE", "Minute"
    HOUR = "HOUR", "Hour"
    DAY = "DAY", "Day"


def _generate_reference():
    return timezone.now().strftime("LASU-%Y%m%d-%H%M%S")


class Reservation(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    hall = models.ForeignKey(Hall, on_delete=models.PROTECT, related_name="reservations")

    event_name = models.CharField(max_length=255, blank=True)
    purpose = models.CharField(max_length=20, choices=ReservationPurpose.choices)
    attendees_count = models.PositiveIntegerField(default=0)

    booking_date = models.DateField()
    start_time = models.TimeField()
    end_time = models.TimeField()
    duration_type = models.CharField(max_length=10, choices=DurationType.choices, default=DurationType.HOUR)

    status = models.CharField(max_length=12, choices=ReservationStatus.choices, default=ReservationStatus.PENDING)
    booking_reference = models.CharField(max_length=40, unique=True, default=_generate_reference, editable=False)
    total_cost = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    coupon = models.ForeignKey("Coupon", on_delete=models.SET_NULL, null=True, blank=True, related_name="reservations")
    discount_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    reminded_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-booking_date", "-start_time"]
        indexes = [
            models.Index(fields=["hall", "booking_date", "start_time", "end_time"]),
            models.Index(fields=["user", "booking_date"]),
            models.Index(fields=["status"]),
        ]

    def __str__(self) -> str:
        return f"{self.booking_reference} - {self.hall.name}"

    def clean(self):
        super().clean()

        # ModelForm validation runs before user/hall are assigned on create; skip dependent checks.
        if not getattr(self, "user_id", None) or not getattr(self, "hall_id", None):
            return

        # Block users with unpaid damages/penalties.
        if DamageReport.objects.filter(user=self.user, is_paid=False, is_forgiven=False).exists() or Penalty.objects.filter(user=self.user, is_paid=False, is_forgiven=False).exists():
            raise ValidationError("You are currently blocked from booking due to unpaid damages/penalties.")

        if self.end_time <= self.start_time:
            raise ValidationError({"end_time": "End time must be after start time."})

        if self.attendees_count and self.hall.capacity and self.attendees_count > self.hall.capacity:
            raise ValidationError({"attendees_count": "Attendees exceed hall capacity."})

        # Prevent overlaps for same hall+date (ignore cancelled/rejected).
        qs = Reservation.objects.filter(hall=self.hall, booking_date=self.booking_date).exclude(id=self.id)
        qs = qs.exclude(status__in=[ReservationStatus.CANCELLED, ReservationStatus.REJECTED])
        qs = qs.filter(start_time__lt=self.end_time, end_time__gt=self.start_time)
        if qs.exists():
            raise ValidationError("This hall is already reserved for the selected time range.")

    def _duration_minutes(self) -> int:
        start_dt = timezone.make_aware(timezone.datetime.combine(self.booking_date, self.start_time))
        end_dt = timezone.make_aware(timezone.datetime.combine(self.booking_date, self.end_time))
        return max(0, int((end_dt - start_dt).total_seconds() // 60))

    def calculate_hall_cost(self) -> Decimal:
        price_per_hour = Decimal(self.hall.price_per_hour or 0)
        minutes = self._duration_minutes()
        if minutes <= 0:
            return Decimal("0.00")

        if self.duration_type == DurationType.MINUTE:
            return (Decimal(minutes) / Decimal(60)) * price_per_hour
        if self.duration_type == DurationType.HOUR:
            hours = Decimal(math.ceil(minutes / 60))
            return hours * price_per_hour
        # DAY: charge full day blocks
        days = Decimal(math.ceil(minutes / (60 * 24)))
        return days * (price_per_hour * Decimal(24))

    def calculate_total_cost(self) -> Decimal:
        total = self.calculate_hall_cost()
        facilities_total = self.reservation_facilities.aggregate(
            total=models.Sum("price_at_booking_time")
        )["total"] or Decimal("0.00")
        subtotal = (total + facilities_total).quantize(Decimal("0.01"))
        if self.coupon and self.coupon.is_valid():
            discount = self.coupon.calculate_discount(subtotal)
            self.discount_amount = discount
            return max(Decimal("0.00"), (subtotal - discount)).quantize(Decimal("0.01"))
        self.discount_amount = Decimal("0.00")
        return subtotal

    def save(self, *args, **kwargs):
        # Keep total_cost consistent
        super().save(*args, **kwargs)
        new_total = self.calculate_total_cost()
        if self.total_cost != new_total or self.discount_amount:
            Reservation.objects.filter(id=self.id).update(total_cost=new_total, discount_amount=self.discount_amount)


class ReservationFacility(models.Model):
    reservation = models.ForeignKey(Reservation, on_delete=models.CASCADE, related_name="reservation_facilities")
    facility = models.ForeignKey(Facility, on_delete=models.PROTECT)
    price_at_booking_time = models.DecimalField(max_digits=12, decimal_places=2)

    class Meta:
        unique_together = ("reservation", "facility")

    def __str__(self) -> str:
        return f"{self.reservation.booking_reference} - {self.facility.name}"


class DamageReport(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    reservation = models.ForeignKey(Reservation, on_delete=models.SET_NULL, null=True, blank=True)
    description = models.TextField()
    amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    is_paid = models.BooleanField(default=False)
    is_forgiven = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"Damage - {self.user} - {self.amount}"


class CouponType(models.TextChoices):
    PERCENTAGE = "PERCENTAGE", "Percentage"
    FIXED = "FIXED", "Fixed"


class Coupon(models.Model):
    code = models.CharField(max_length=50, unique=True)
    discount_type = models.CharField(max_length=20, choices=CouponType.choices)
    value = models.DecimalField(max_digits=10, decimal_places=2)
    active = models.BooleanField(default=True)
    expiry_date = models.DateTimeField(null=True, blank=True)
    usage_limit = models.PositiveIntegerField(default=0, help_text="0 means unlimited")
    used_count = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["code"]

    def __str__(self) -> str:
        return self.code

    def is_valid(self) -> bool:
        if not self.active:
            return False
        if self.expiry_date and timezone.now() > self.expiry_date:
            return False
        if self.usage_limit and self.used_count >= self.usage_limit:
            return False
        return True

    def calculate_discount(self, amount: Decimal) -> Decimal:
        if amount <= 0:
            return Decimal("0.00")
        if self.discount_type == CouponType.PERCENTAGE:
            pct = min(Decimal("100.00"), max(Decimal("0.00"), Decimal(self.value)))
            return (amount * pct / Decimal("100")).quantize(Decimal("0.01"))
        return min(amount, Decimal(self.value)).quantize(Decimal("0.01"))


class Penalty(models.Model):
    title = models.CharField(max_length=200)
    description = models.TextField()
    amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="penalties")
    reservation = models.ForeignKey(Reservation, on_delete=models.SET_NULL, null=True, blank=True, related_name="penalties")
    is_paid = models.BooleanField(default=False)
    is_forgiven = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"Penalty - {self.user} - {self.amount}"
