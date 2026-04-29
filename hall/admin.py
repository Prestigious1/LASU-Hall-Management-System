from django.contrib import admin
from django.contrib.admin.widgets import AdminTextareaWidget
from django.db import models

from hall.models import Facility, Hall, HallBookmark, HallFacility, HallImage

try:
    from django_ckeditor_5.widgets import CKEditor5Widget
except Exception:  # pragma: no cover - safe fallback
    CKEditor5Widget = AdminTextareaWidget


class HallImageInline(admin.TabularInline):
    model = HallImage
    extra = 1


@admin.register(Hall)
class HallAdmin(admin.ModelAdmin):
    list_display = ("name", "hall_type", "capacity", "faculty", "building", "price_per_hour", "is_active")
    list_filter = ("hall_type", "faculty", "is_active")
    search_fields = ("name", "faculty", "building", "location_description")
    inlines = [HallImageInline]
    formfield_overrides = {
        models.TextField: {"widget": CKEditor5Widget(config_name="extends")},
    }


@admin.register(Facility)
class FacilityAdmin(admin.ModelAdmin):
    list_display = ("name", "price", "is_active")
    list_filter = ("is_active",)
    search_fields = ("name",)


@admin.register(HallFacility)
class HallFacilityAdmin(admin.ModelAdmin):
    list_display = ("hall", "facility")
    list_filter = ("hall", "facility")
    search_fields = ("hall__name", "facility__name")


@admin.register(HallBookmark)
class HallBookmarkAdmin(admin.ModelAdmin):
    list_display = ("user", "hall", "created_at")
    list_filter = ("created_at",)
    search_fields = ("user__email", "hall__name")
