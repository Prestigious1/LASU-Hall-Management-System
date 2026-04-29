from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render

from notifications.models import Notification


@login_required
def inbox(request):
    qs = Notification.objects.filter(user=request.user).order_by("-created_at")
    unread_count = qs.filter(is_read=False).count()
    return render(request, "notifications/inbox.html", {"notifications": qs[:200], "unread_count": unread_count})


@login_required
def mark_read(request, pk: int):
    n = get_object_or_404(Notification, pk=pk, user=request.user)
    if request.method != "POST":
        return HttpResponse(status=405)
    if not n.is_read:
        n.is_read = True
        n.save(update_fields=["is_read"])
    return redirect("notifications:inbox")


@login_required
def mark_all_read(request):
    if request.method != "POST":
        return HttpResponse(status=405)
    Notification.objects.filter(user=request.user, is_read=False).update(is_read=True)
    return redirect("notifications:inbox")
