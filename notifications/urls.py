from django.urls import path

from notifications import views


app_name = "notifications"

urlpatterns = [
    path("", views.inbox, name="inbox"),
    path("mark-read/<int:pk>/", views.mark_read, name="mark_read"),
    path("mark-all-read/", views.mark_all_read, name="mark_all_read"),
]

