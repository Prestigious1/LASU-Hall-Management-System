from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin

from users.models import User


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    fieldsets = DjangoUserAdmin.fieldsets + (
        (
            "LASU Hall System",
            {
                "fields": (
                    "phone_number",
                    "role",
                    "department",
                    "profile_image",
                    "is_verified",
                    "is_blocked",
                )
            },
        ),
    )
    list_display = ("username", "email", "role", "department", "is_verified", "is_blocked", "is_staff", "is_superuser")
    list_filter = ("role", "is_verified", "is_blocked", "is_staff", "is_superuser", "is_active")
    search_fields = ("username", "email", "phone_number", "department")
