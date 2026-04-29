from datetime import datetime
from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db import models
from django.http import JsonResponse
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render

from hall.models import Facility, Hall
from hall.views import hall_booking_context
from reservations.forms import ReservationCreateForm
from reservations.models import Coupon, Reservation, ReservationStatus
from reservations.pdf import build_reservation_receipt_pdf


def _can_view_all(user):
    return getattr(user, "role", None) in ["ADMIN", "STAFF"]


@login_required
def my_reservations(request):
    qs = Reservation.objects.select_related("hall", "user")
    if not _can_view_all(request.user):
        qs = qs.filter(user=request.user)
    return render(request, "reservations/my_reservations.html", {"reservations": qs})


@login_required
def create_reservation(request, hall_id: int):
    hall = get_object_or_404(Hall, id=hall_id, is_active=True)
    if request.method != "POST":
        return redirect("hall:hall_detail", pk=hall.id)

    form = ReservationCreateForm(request.POST)
    if not form.is_valid():
        return render(request, "hall/hall_detail.html", hall_booking_context(request, hall, form))

    reservation: Reservation = form.save(commit=False)
    reservation.user = request.user
    reservation.hall = hall

    try:
        reservation.full_clean()
    except ValidationError as e:
        for msg in e.messages:
            messages.error(request, msg)
        return render(request, "hall/hall_detail.html", hall_booking_context(request, hall, form))

    reservation.save()

    # Facilities snapshot pricing at booking time
    facilities = form.cleaned_data.get("facilities") or []
    for f in facilities:
        reservation.reservation_facilities.create(facility=f, price_at_booking_time=f.price)

    coupon_code = (form.cleaned_data.get("coupon_code") or "").strip().upper()
    applied_coupon = None
    if coupon_code:
        applied_coupon = Coupon.objects.filter(code__iexact=coupon_code).first()
        if applied_coupon and applied_coupon.is_valid():
            reservation.coupon = applied_coupon

    # Recalculate total_cost (hall + facilities ± coupon); must run after M2M-style rows exist
    reservation.save()

    if applied_coupon and applied_coupon.is_valid():
        applied_coupon.used_count = models.F("used_count") + 1
        applied_coupon.save(update_fields=["used_count"])
        applied_coupon.refresh_from_db(fields=["used_count"])

    reservation.refresh_from_db()
    total = reservation.total_cost or Decimal("0")
    if total > 0:
        reservation.status = ReservationStatus.PENDING
        reservation.save(update_fields=["status"])
        messages.success(
            request,
            f"Reservation saved (reference {reservation.booking_reference}). "
            "Complete Paystack payment to confirm your booking.",
        )
        return redirect("payments:start_reservation_payment", booking_reference=reservation.booking_reference)

    reservation.status = ReservationStatus.APPROVED
    reservation.save(update_fields=["status"])
    messages.success(request, f"Reservation confirmed (no payment required). Reference: {reservation.booking_reference}")
    return redirect("reservations:my_reservations")


@login_required
def availability_api(request):
    hall_id = request.GET.get("hall_id")
    booking_date = request.GET.get("booking_date")
    start_time = request.GET.get("start_time")
    end_time = request.GET.get("end_time")

    if not all([hall_id, booking_date, start_time, end_time]):
        return JsonResponse({"available": False, "message": "Select date and time range."}, status=400)

    try:
        hall = Hall.objects.get(id=int(hall_id), is_active=True)
        day = datetime.strptime(booking_date, "%Y-%m-%d").date()
        start_t = datetime.strptime(start_time, "%H:%M").time()
        end_t = datetime.strptime(end_time, "%H:%M").time()
    except Exception:
        return JsonResponse({"available": False, "message": "Invalid input."}, status=400)

    if end_t <= start_t:
        return JsonResponse({"available": False, "message": "End time must be after start time."}, status=400)

    conflict = Reservation.objects.filter(
        hall=hall,
        booking_date=day,
        start_time__lt=end_t,
        end_time__gt=start_t,
    ).exclude(status__in=["CANCELLED", "REJECTED"]).exists()

    if conflict:
        return JsonResponse({"available": False, "message": "Already booked ❌"})
    return JsonResponse({"available": True, "message": "Available ✅"})


@login_required
def cost_preview(request):
    hall_id = request.GET.get("hall_id")
    booking_date = request.GET.get("booking_date")
    start_time = request.GET.get("start_time")
    end_time = request.GET.get("end_time")
    duration_type = request.GET.get("duration_type") or "HOUR"
    facility_ids = request.GET.getlist("facilities")
    coupon_code = (request.GET.get("coupon_code") or "").strip().upper()

    if not all([hall_id, booking_date, start_time, end_time]):
        return JsonResponse({"total_cost": "0.00"})

    hall = get_object_or_404(Hall, id=int(hall_id), is_active=True)
    tmp = Reservation(
        user=request.user,
        hall=hall,
        purpose="LECTURE",
        booking_date=datetime.strptime(booking_date, "%Y-%m-%d").date(),
        start_time=datetime.strptime(start_time, "%H:%M").time(),
        end_time=datetime.strptime(end_time, "%H:%M").time(),
        duration_type=duration_type,
    )
    hall_cost = tmp.calculate_hall_cost()
    fac_sum = Facility.objects.filter(id__in=facility_ids).aggregate(total=models.Sum("price"))["total"]
    facilities_total = Decimal(str(fac_sum)) if fac_sum is not None else Decimal("0.00")
    subtotal = (hall_cost + facilities_total).quantize(Decimal("0.01"))
    discount = Decimal("0.00")
    total = subtotal
    if coupon_code:
        coupon = Coupon.objects.filter(code__iexact=coupon_code).first()
        if coupon and coupon.is_valid():
            discount = coupon.calculate_discount(subtotal).quantize(Decimal("0.01"))
            total = max(Decimal("0.00"), (subtotal - discount)).quantize(Decimal("0.01"))
    return JsonResponse({"total_cost": f"{total:.2f}", "discount_amount": f"{discount:.2f}"})


@login_required
def validate_coupon(request):
    code = (request.GET.get("code") or request.POST.get("code") or "").strip().upper()
    if not code:
        return JsonResponse({"valid": False, "message": "Enter a coupon code."}, status=400)
    coupon = Coupon.objects.filter(code__iexact=code).first()
    if not coupon or not coupon.is_valid():
        return JsonResponse({"valid": False, "message": "Invalid or inactive coupon."}, status=400)
    return JsonResponse({"valid": True, "message": "Coupon is valid and will be applied at checkout."})


@login_required
def receipt_pdf(request, booking_reference: str):
    reservation = get_object_or_404(Reservation, booking_reference=booking_reference)
    if not _can_view_all(request.user) and reservation.user != request.user:
        return HttpResponse(status=403)
    pdf_bytes = build_reservation_receipt_pdf(reservation=reservation, request=request)
    resp = HttpResponse(pdf_bytes, content_type="application/pdf")
    resp["Content-Disposition"] = f'attachment; filename="{booking_reference}.pdf"'
    return resp


@login_required
def verify_reservation(request, booking_reference: str):
    reservation = get_object_or_404(Reservation, booking_reference=booking_reference)
    if not _can_view_all(request.user) and reservation.user != request.user:
        return HttpResponse(status=403)
    return render(request, "reservations/verify.html", {"reservation": reservation})


@login_required
def calendar_view(request):
    return render(request, "reservations/calendar.html", {"can_view_all": _can_view_all(request.user)})


@login_required
def calendar_events(request):
    qs = Reservation.objects.select_related("hall", "user")
    if not _can_view_all(request.user):
        qs = qs.filter(user=request.user)

    events = []
    for r in qs:
        start_dt = datetime.combine(r.booking_date, r.start_time)
        end_dt = datetime.combine(r.booking_date, r.end_time)
        events.append(
            {
                "id": r.id,
                "title": f"{r.hall.name} | {r.purpose}",
                "start": start_dt.isoformat(),
                "end": end_dt.isoformat(),
            }
        )
    return JsonResponse(events, safe=False)
