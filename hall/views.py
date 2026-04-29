from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from datetime import timedelta

from django.db import models
from django.db.models import Q

from core.models import Announcement, ContactMessage, FAQ
from hall.models import Hall, HallBookmark
from notifications.models import Notification
from reservations.models import Reservation
from reservations.forms import ReservationCreateForm


def home(request):
    halls = Hall.objects.filter(is_active=True)[:6]
    hero_halls = Hall.objects.filter(is_active=True).exclude(gallery_images__isnull=True).distinct()[:5]
    announcements = Announcement.objects.filter(is_published=True).order_by("-created_at")[:3]
    return render(request, "hall/home.html", {"halls": halls, "hero_halls": hero_halls, "announcements": announcements})


def hall_list(request):
    qs = Hall.objects.filter(is_active=True).order_by("faculty", "building", "name")
    q = (request.GET.get("q") or "").strip()
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(faculty__icontains=q) | Q(building__icontains=q))
    return render(request, "hall/hall_list.html", {"halls": qs, "q": q})


@login_required
def dashboard(request):
    today = timezone.localdate()

    my_qs = Reservation.objects.select_related("hall").filter(user=request.user)
    upcoming = my_qs.exclude(status__in=["CANCELLED", "REJECTED"]).filter(booking_date__gte=today).count() if today else 0
    pending = my_qs.filter(status="PENDING").count()
    halls_count = Hall.objects.filter(is_active=True).count()
    unread_notifications = Notification.objects.filter(user=request.user, is_read=False).count()
    bookmarks = HallBookmark.objects.select_related("hall").filter(user=request.user).order_by("-created_at")[:6]
    # Basic chart datasets
    trend_labels = []
    trend_counts = []
    for i in range(5, -1, -1):
        day = today - timedelta(days=i)
        trend_labels.append(day.strftime("%d %b"))
        trend_counts.append(my_qs.filter(booking_date=day).count())
    usage = (
        my_qs.values("hall__name")
        .annotate(total=models.Count("id"))
        .order_by("-total")[:5]
    )
    usage_labels = [u["hall__name"] for u in usage]
    usage_counts = [u["total"] for u in usage]

    return render(
        request,
        "hall/dashboard.html",
        {
            "upcoming": upcoming,
            "pending": pending,
            "halls_count": halls_count,
            "unread_notifications": unread_notifications,
            "bookmarks": bookmarks,
            "trend_labels": trend_labels,
            "trend_counts": trend_counts,
            "usage_labels": usage_labels,
            "usage_counts": usage_counts,
            "can_view_reports": getattr(request.user, "role", None) in ["ADMIN", "STAFF"],
        },
    )


def hall_booking_context(request, hall, form):
    bookmarked = (
        request.user.is_authenticated
        and HallBookmark.objects.filter(user=request.user, hall=hall).exists()
    )
    suggested = (
        Hall.objects.filter(is_active=True)
        .exclude(id=hall.id)
        .filter(Q(faculty=hall.faculty) | Q(hall_type=hall.hall_type))
        .annotate(popularity=models.Count("reservations"))
        .order_by("-popularity", "-capacity")[:6]
    )
    return {
        "hall": hall,
        "form": form,
        "bookmarked": bookmarked,
        "suggested_halls": suggested,
        "hall_images": hall.gallery_images.all(),
    }


def hall_detail(request, pk):
    hall = get_object_or_404(Hall, pk=pk, is_active=True)
    form = ReservationCreateForm()
    return render(request, "hall/hall_detail.html", hall_booking_context(request, hall, form))


@login_required
def toggle_bookmark(request, pk):
    hall = get_object_or_404(Hall, pk=pk, is_active=True)
    obj = HallBookmark.objects.filter(user=request.user, hall=hall)
    if obj.exists():
        obj.delete()
        messages.success(request, "Hall removed from bookmarks.")
    else:
        HallBookmark.objects.create(user=request.user, hall=hall)
        messages.success(request, "Hall bookmarked.")
    return redirect("hall:hall_detail", pk=hall.pk)


@login_required
def my_bookmarks(request):
    bookmarks = HallBookmark.objects.select_related("hall").filter(user=request.user).order_by("-created_at")
    return render(request, "hall/bookmarks.html", {"bookmarks": bookmarks})


def faq_page(request):
    faqs = FAQ.objects.filter(is_active=True).order_by("-created_at")
    return render(request, "hall/faq.html", {"faqs": faqs})


def announcements_page(request):
    qs = Announcement.objects.filter(is_published=True).order_by("-created_at")
    paginator = Paginator(qs, 10)
    page_obj = paginator.get_page(request.GET.get("page"))
    return render(request, "hall/announcements.html", {"page_obj": page_obj})


def contact_page(request):
    if request.method == "POST":
        ContactMessage.objects.create(
            name=(request.POST.get("name") or "").strip(),
            email=(request.POST.get("email") or "").strip(),
            subject=(request.POST.get("subject") or "").strip(),
            message=(request.POST.get("message") or "").strip(),
        )
        messages.success(request, "Thanks for contacting LASU Hall Management. We will reply soon.")
        return redirect("hall:contact")
    return render(request, "hall/contact.html")
