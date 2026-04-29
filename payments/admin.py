from django.contrib import admin

from payments.models import Payment


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = (
        "reservation",
        "damage_report",
        "penalty",
        "user",
        "amount",
        "currency",
        "status",
        "provider",
        "payment_method",
        "paystack_reference",
        "transaction_reference",
        "created_at",
    )
    list_filter = ("status", "provider", "payment_method", "created_at")
    search_fields = ("reservation__booking_reference", "user__email", "paystack_reference", "transaction_reference", "penalty__title")
