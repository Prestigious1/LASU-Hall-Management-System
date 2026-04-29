import csv
from datetime import datetime, timedelta

from django.contrib.auth.decorators import login_required
from django.db.models import Count, Sum
from django.http import HttpResponse
from django.shortcuts import render
from django.utils import timezone

from payments.models import Payment, PaymentStatus
from reservations.models import Reservation
from reports.pdf import build_reports_dashboard_pdf
from hall.models import Hall


def _date_filtered_qs(request, qs, field_name: str):
    period = (request.GET.get("period") or "monthly").lower()
    today = timezone.localdate()
    start = None
    end = None
    if period == "daily":
        start, end = today, today
    elif period == "weekly":
        start = today - timedelta(days=today.weekday())
        end = today
    elif period == "monthly":
        start = today.replace(day=1)
        end = today
    elif period == "custom":
        try:
            start = datetime.strptime(request.GET.get("start_date") or "", "%Y-%m-%d").date()
            end = datetime.strptime(request.GET.get("end_date") or "", "%Y-%m-%d").date()
        except Exception:
            start = end = None
    if start and end:
        return qs.filter(**{f"{field_name}__gte": start, f"{field_name}__lte": end}), start, end, period
    return qs, None, None, period


def _xlsx_response(filename: str):
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    resp = HttpResponse(content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    resp["Content-Disposition"] = f'attachment; filename="{filename}"'
    return wb, ws, resp


def _can_view_reports(user):
    return getattr(user, "role", None) in ["ADMIN", "STAFF"]


@login_required
def admin_reports_dashboard(request):
    if not _can_view_reports(request.user):
        return HttpResponse(status=403)

    today = timezone.localdate()
    start_week = today - timedelta(days=today.weekday())
    start_month = today.replace(day=1)

    qs = Reservation.objects.all()
    qs, start_date, end_date, period = _date_filtered_qs(request, qs, "booking_date")
    paid_payments = Payment.objects.filter(status=PaymentStatus.PAID)

    stats = {
        "daily": qs.filter(booking_date=today).count(),
        "weekly": qs.filter(booking_date__gte=start_week, booking_date__lte=today).count(),
        "monthly": qs.filter(booking_date__gte=start_month, booking_date__lte=today).count(),
        "yearly": qs.filter(booking_date__year=today.year).count(),
        # Revenue is based on PAID payments (not just reservation totals).
        "revenue_total": paid_payments.aggregate(total=Sum("amount"))["total"] or 0,
        "total_bookings": qs.count(),
        "active_bookings": qs.exclude(status__in=["CANCELLED", "REJECTED", "COMPLETED"]).count(),
        "halls_total": Hall.objects.filter(is_active=True).count(),
    }

    most_used = (
        qs.values("hall__name")
        .annotate(total=Count("id"))
        .order_by("-total")[:10]
    )

    # Peak booking hours (top 8) based on reservation start_time hour.
    peak_hours = (
        qs.values("start_time__hour")
        .annotate(total=Count("id"))
        .order_by("-total")[:8]
    )
    peak_labels = [str(row["start_time__hour"]).zfill(2) + ":00" for row in peak_hours]
    peak_counts = [row["total"] for row in peak_hours]

    # Revenue by month (current year), based on PAID payments.
    revenue_by_month = (
        paid_payments.filter(created_at__year=today.year)
        .values("created_at__month")
        .annotate(total=Sum("amount"))
        .order_by("created_at__month")
    )
    revenue_labels = [str(r["created_at__month"]).zfill(2) for r in revenue_by_month]
    revenue_totals = [float(r["total"] or 0) for r in revenue_by_month]
    status_dist = qs.values("status").annotate(total=Count("id")).order_by("status")
    status_labels = [s["status"] for s in status_dist]
    status_counts = [s["total"] for s in status_dist]

    return render(
        request,
        "reports/dashboard.html",
        {
            "stats": stats,
            "most_used": most_used,
            "peak_labels": peak_labels,
            "peak_counts": peak_counts,
            "revenue_labels": revenue_labels,
            "revenue_totals": revenue_totals,
            "now": timezone.localtime(),
            "status_labels": status_labels,
            "status_counts": status_counts,
            "period": period,
            "start_date": start_date,
            "end_date": end_date,
        },
    )


@login_required
def export_reservations_csv(request):
    if not _can_view_reports(request.user):
        return HttpResponse(status=403)

    resp = HttpResponse(content_type="text/csv")
    resp["Content-Disposition"] = 'attachment; filename="reservations.csv"'
    writer = csv.writer(resp)
    writer.writerow(["reference", "user", "hall", "date", "start_time", "end_time", "purpose", "status", "total_cost"])

    for r in Reservation.objects.select_related("user", "hall").order_by("-created_at")[:5000]:
        writer.writerow([
            r.booking_reference,
            getattr(r.user, "email", ""),
            r.hall.name,
            r.booking_date,
            r.start_time,
            r.end_time,
            r.purpose,
            r.status,
            r.total_cost,
        ])

    return resp


@login_required
def export_payments_csv(request):
    if not _can_view_reports(request.user):
        return HttpResponse(status=403)

    resp = HttpResponse(content_type="text/csv")
    resp["Content-Disposition"] = 'attachment; filename="payments.csv"'
    writer = csv.writer(resp)
    writer.writerow(["id", "user", "reservation_ref", "amount", "currency", "status", "method", "provider", "reference", "created_at"])

    qs = Payment.objects.select_related("user", "reservation").order_by("-created_at")[:5000]
    for p in qs:
        writer.writerow([
            p.id,
            getattr(p.user, "email", ""),
            getattr(p.reservation, "booking_reference", ""),
            p.amount,
            p.currency,
            p.status,
            p.payment_method,
            getattr(p, "provider", ""),
            p.paystack_reference or p.transaction_reference,
            p.created_at,
        ])
    return resp


@login_required
def export_dashboard_pdf(request):
    if not _can_view_reports(request.user):
        return HttpResponse(status=403)

    pdf_bytes = build_reports_dashboard_pdf(request=request)
    resp = HttpResponse(pdf_bytes, content_type="application/pdf")
    resp["Content-Disposition"] = 'attachment; filename="reports_dashboard.pdf"'
    return resp


@login_required
def export_report_xlsx(request, report_type: str):
    if not _can_view_reports(request.user):
        return HttpResponse(status=403)

    if report_type == "hall-usage":
        qs = Reservation.objects.all()
        qs, *_ = _date_filtered_qs(request, qs, "booking_date")
        rows = qs.values("hall__name").annotate(total=Count("id")).order_by("-total")
        wb, ws, resp = _xlsx_response("hall_usage_report.xlsx")
        ws.append(["Hall", "Bookings"])
        for r in rows:
            ws.append([r["hall__name"], r["total"]])
    elif report_type == "all-halls":
        wb, ws, resp = _xlsx_response("all_halls_report.xlsx")
        ws.append(["Name", "Type", "Capacity", "Faculty", "Building", "Price/hour", "Active"])
        for h in Hall.objects.order_by("faculty", "building", "name"):
            ws.append([h.name, h.hall_type, h.capacity, h.faculty, h.building, float(h.price_per_hour), h.is_active])
    elif report_type == "revenue":
        qs = Payment.objects.filter(status=PaymentStatus.PAID)
        qs, *_ = _date_filtered_qs(request, qs, "created_at")
        wb, ws, resp = _xlsx_response("revenue_report.xlsx")
        ws.append(["Payment ID", "Reservation", "User", "Amount", "Date"])
        for p in qs.select_related("reservation", "user"):
            ws.append([p.id, getattr(p.reservation, "booking_reference", ""), getattr(p.user, "email", ""), float(p.amount), p.created_at.strftime("%Y-%m-%d %H:%M")])
        ws.append([])
        ws.append(["TOTAL", "", "", float(qs.aggregate(total=Sum("amount"))["total"] or 0), ""])
    elif report_type == "bookings":
        qs = Reservation.objects.all()
        qs, *_ = _date_filtered_qs(request, qs, "booking_date")
        wb, ws, resp = _xlsx_response("booking_report.xlsx")
        ws.append(["Reference", "User", "Hall", "Date", "Start", "End", "Status", "Total"])
        for r in qs.select_related("user", "hall"):
            ws.append([r.booking_reference, getattr(r.user, "email", ""), r.hall.name, str(r.booking_date), str(r.start_time), str(r.end_time), r.status, float(r.total_cost)])
    else:
        return HttpResponse("Invalid report type", status=400)

    wb.save(resp)
    return resp
