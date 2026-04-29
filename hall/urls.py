from django.urls import path

from hall import views

app_name = "hall"

urlpatterns = [
    path("", views.home, name="home"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("bookmarks/", views.my_bookmarks, name="bookmarks"),
    path("faq/", views.faq_page, name="faq"),
    path("announcements/", views.announcements_page, name="announcements"),
    path("contact/", views.contact_page, name="contact"),
    path("halls/", views.hall_list, name="hall_list"),
    path("halls/<int:pk>/", views.hall_detail, name="hall_detail"),
    path("halls/<int:pk>/bookmark/", views.toggle_bookmark, name="toggle_bookmark"),
]
