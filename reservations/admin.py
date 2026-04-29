from django.contrib import admin
from django.contrib.admin.widgets import AdminTextareaWidget
from django.db import models

from reservations.models import Coupon, DamageReport, Penalty, Reservation, ReservationFacility

try:
    from django_ckeditor_5.widgets import CKEditor5Widget
except Exception:  # pragma: no cover
    CKEditor5Widget = AdminTextareaWidget


@admin.register(Reservation)
class ReservationAdmin(admin.ModelAdmin):
    list_display = (
        "booking_reference",
        "booking_date",
        "start_time",
        "end_time",
        "hall",
        "purpose",
        "status",
        "user",
        "total_cost",
        "created_at",
    )
    list_filter = ("status", "purpose", "booking_date", "hall")
    search_fields = ("booking_reference", "user__email", "user__username", "hall__name")
    actions = ["approve", "reject", "mark_completed", "mark_cancelled"]

    @admin.action(description="Approve selected reservations")
    def approve(self, request, queryset):
        queryset.update(status="APPROVED")

    @admin.action(description="Reject selected reservations")
    def reject(self, request, queryset):
        queryset.update(status="REJECTED")

    @admin.action(description="Mark selected reservations as completed")
    def mark_completed(self, request, queryset):
        queryset.update(status="COMPLETED")

    @admin.action(description="Cancel selected reservations")
    def mark_cancelled(self, request, queryset):
        queryset.update(status="CANCELLED")


@admin.register(ReservationFacility)
class ReservationFacilityAdmin(admin.ModelAdmin):
    list_display = ("reservation", "facility", "price_at_booking_time")
    list_filter = ("facility",)
    search_fields = ("reservation__booking_reference", "facility__name")


@admin.register(DamageReport)
class DamageReportAdmin(admin.ModelAdmin):
    list_display = ("user", "reservation", "amount", "is_paid", "is_forgiven", "created_at")
    list_filter = ("is_paid", "is_forgiven", "created_at")
    search_fields = ("user__email", "reservation__booking_reference")
    actions = ["mark_paid", "forgive"]

    @admin.action(description="Mark selected damages as paid")
    def mark_paid(self, request, queryset):
        queryset.update(is_paid=True)

    @admin.action(description="Forgive selected damages (clears blocking)")
    def forgive(self, request, queryset):
        queryset.update(is_forgiven=True, is_paid=False)


@admin.register(Penalty)
class PenaltyAdmin(admin.ModelAdmin):
    list_display = ("title", "user", "reservation", "amount", "is_paid", "is_forgiven", "created_at")
    list_filter = ("is_paid", "is_forgiven", "created_at")
    search_fields = ("title", "user__email", "reservation__booking_reference")
    actions = ["mark_paid", "forgive"]
    formfield_overrides = {
        models.TextField: {"widget": CKEditor5Widget(config_name="extends")},
    }

    @admin.action(description="Mark selected penalties as paid")
    def mark_paid(self, request, queryset):
        queryset.update(is_paid=True)

    @admin.action(description="Forgive selected penalties")
    def forgive(self, request, queryset):
        queryset.update(is_forgiven=True, is_paid=False)


@admin.register(Coupon)
class CouponAdmin(admin.ModelAdmin):
    list_display = ("code", "discount_type", "value", "active", "expiry_date", "usage_limit", "used_count")
    list_filter = ("active", "discount_type", "expiry_date")
    search_fields = ("code",)

