from django.urls import path

from reservations import views

app_name = "reservations"

urlpatterns = [
    path("my/", views.my_reservations, name="my_reservations"),
    path("create/<int:hall_id>/", views.create_reservation, name="create"),
    path("availability/", views.availability_api, name="availability_api"),
    path("cost-preview/", views.cost_preview, name="cost_preview"),
    path("validate-coupon/", views.validate_coupon, name="validate_coupon"),
    path("receipt/<str:booking_reference>/", views.receipt_pdf, name="receipt_pdf"),
    path("verify/<str:booking_reference>/", views.verify_reservation, name="verify_reservation"),
    path("calendar/", views.calendar_view, name="calendar"),
    path("calendar/events/", views.calendar_events, name="calendar_events"),
]

