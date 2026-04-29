from __future__ import annotations

import uuid
from decimal import Decimal

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import models
from urllib.parse import quote

from django.http import HttpResponse, HttpResponseRedirect, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET

from core.services import create_audit_log, notify_and_email
from payments.models import Payment, PaymentMethod, PaymentStatus
from payments.paystack import PaystackError, initialize_transaction, verify_transaction
from payments.paystack_utils import (
    amount_kobo_matches_payment,
    get_paystack_verify_callback_url,
    naira_to_kobo,
    paystack_secret_configured,
    sign_checkout_token,
    sign_failure_token,
    unsign_checkout_token,
    unsign_failure_token,
)
from payments.pdf import build_payment_invoice_pdf
from reservations.models import Coupon, DamageReport, Penalty, Reservation, ReservationStatus


def _can_view_all(user) -> bool:
    return getattr(user, "role", None) in ["ADMIN", "STAFF"]


def _new_reference(prefix: str = "PS") -> str:
    return f"{prefix}_{uuid.uuid4().hex[:20]}"


def _payment_confirmation_message(payment: Payment) -> str:
    head = f"Payment received: ₦{payment.amount} (reference {payment.paystack_reference}).\n"
    r = payment.reservation
    if r and not payment.damage_report_id and not payment.penalty_id:
        return head + (
            f"Booking reference: {r.booking_reference}\n"
            f"Hall: {r.hall.name}\n"
            f"Date: {r.booking_date} {r.start_time}–{r.end_time}\n"
            "Download your receipt from the portal under My reservations or Payments."
        )
    if payment.penalty_id or payment.damage_report_id:
        return head + "This payment was recorded against a penalty or damage balance on your account.\n"
    if r:
        return head + f"Related booking reference: {r.booking_reference}\n"
    return head


def _finalize_paystack_payment(*, payment: Payment, verification_payload: dict | None, audit_user) -> None:
    if payment.status == PaymentStatus.PAID:
        return
    payment.status = PaymentStatus.PAID
    payment.transaction_reference = (
        payment.transaction_reference
        or (verification_payload or {}).get("reference")
        or payment.paystack_reference
    )
    if verification_payload:
        payment.metadata = {**(payment.metadata or {}), "paystack_verify": verification_payload}
    payment.save(update_fields=["status", "transaction_reference", "metadata"])

    if payment.damage_report_id:
        DamageReport.objects.filter(id=payment.damage_report_id).update(is_paid=True)
    if payment.penalty_id:
        Penalty.objects.filter(id=payment.penalty_id).update(is_paid=True)

    is_hall_booking_payment = not payment.damage_report_id and not payment.penalty_id
    if (
        payment.reservation_id
        and is_hall_booking_payment
        and payment.reservation.status == ReservationStatus.PENDING
    ):
        payment.reservation.status = ReservationStatus.APPROVED
        payment.reservation.save(update_fields=["status"])

    notify_and_email(
        user=payment.user,
        title="LASU Hall — payment confirmed",
        message=_payment_confirmation_message(payment),
    )
    create_audit_log(user=audit_user, action=f"payment_paid:{payment.paystack_reference}", model_name="Payment")


def _mark_payment_failed(*, payment: Payment, reason: str, payload: dict | None = None) -> None:
    if payment.status == PaymentStatus.PAID:
        return
    payment.status = PaymentStatus.FAILED
    meta = {**(payment.metadata or {}), "failure_reason": reason}
    if payload is not None:
        meta["paystack_verify"] = payload
    payment.metadata = meta
    payment.save(update_fields=["status", "metadata"])


@login_required
def my_payments(request):
    qs = Payment.objects.select_related("reservation", "user", "damage_report", "penalty")
    if not _can_view_all(request.user):
        qs = qs.filter(user=request.user)
    return render(request, "payments/my_payments.html", {"payments": qs})


@login_required
def payment_detail(request, pk: int):
    payment = get_object_or_404(Payment.objects.select_related("reservation", "user", "damage_report", "penalty"), pk=pk)
    if not _can_view_all(request.user) and payment.user != request.user:
        return HttpResponse(status=403)
    return render(request, "payments/payment_detail.html", {"payment": payment})


@login_required
def start_reservation_payment(request, booking_reference: str):
    reservation = get_object_or_404(
        Reservation.objects.select_related("hall", "user"),
        booking_reference=booking_reference,
    )
    if not _can_view_all(request.user) and reservation.user != request.user:
        return HttpResponse(status=403)

    if reservation.status in [ReservationStatus.REJECTED, ReservationStatus.CANCELLED]:
        messages.error(request, "This reservation cannot be paid.")
        return redirect("reservations:my_reservations")

    if reservation.status != ReservationStatus.PENDING:
        messages.info(request, "No payment is required for this reservation in its current state.")
        return redirect("reservations:my_reservations")

    amount = reservation.total_cost or Decimal("0.00")
    if amount <= 0:
        messages.error(request, "This reservation has no payable amount.")
        return redirect("reservations:my_reservations")

    payment = (
        Payment.objects.filter(
            reservation=reservation,
            user=reservation.user,
            status=PaymentStatus.PENDING,
            damage_report__isnull=True,
            penalty__isnull=True,
        )
        .order_by("-created_at")
        .first()
    )
    if payment and payment.amount != amount:
        _mark_payment_failed(payment=payment, reason="Superseded: reservation total changed")
        payment = None

    if payment is None:
        payment = Payment.objects.create(
            user=reservation.user,
            reservation=reservation,
            amount=amount,
            status=PaymentStatus.PENDING,
            payment_method=PaymentMethod.CARD,
            paystack_reference=_new_reference("LASU_RES"),
            transaction_reference="",
            metadata={
                "kind": "reservation",
                "amount_kobo": naira_to_kobo(amount),
                "reservation_reference": reservation.booking_reference,
            },
        )
        create_audit_log(user=request.user, action=f"payment_init:{payment.paystack_reference}", model_name="Payment")

    callback_url = get_paystack_verify_callback_url(request=request)

    if not (payment.metadata or {}).get("authorization_url") or (payment.metadata or {}).get("paystack_init_error"):
        try:
            init = initialize_transaction(
                email=payment.user.email or "no-reply@example.com",
                amount_kobo=naira_to_kobo(payment.amount),
                reference=payment.paystack_reference,
                callback_url=callback_url,
                metadata=payment.metadata,
            )
            payment.paystack_access_code = init.access_code
            payment.metadata = {
                **(payment.metadata or {}),
                "authorization_url": init.authorization_url,
            }
            payment.metadata.pop("paystack_init_error", None)
            payment.save(update_fields=["paystack_access_code", "metadata"])
        except PaystackError as e:
            payment.metadata = {**(payment.metadata or {}), "paystack_init_error": str(e)}
            payment.save(update_fields=["metadata"])

    return render(
        request,
        "payments/start_payment.html",
        {
            "payment": payment,
            "reservation": reservation,
            "callback_url": callback_url,
            "authorization_url": (payment.metadata or {}).get("authorization_url") or "",
            "amount_kobo": naira_to_kobo(payment.amount),
            "paystack_public_key": getattr(settings, "PAYSTACK_PUBLIC_KEY", "") or "",
            "paystack_configured": paystack_secret_configured(),
            "debug": settings.DEBUG,
        },
    )


@login_required
def start_damage_payment(request, damage_id: int):
    damage = get_object_or_404(DamageReport.objects.select_related("user", "reservation"), pk=damage_id)
    if not _can_view_all(request.user) and damage.user != request.user:
        return HttpResponse(status=403)

    if damage.is_paid or damage.is_forgiven:
        messages.info(request, "This penalty has already been settled.")
        return redirect("reservations:my_reservations")

    amount = damage.amount or Decimal("0.00")
    if amount <= 0:
        messages.error(request, "This penalty has no payable amount.")
        return redirect("reservations:my_reservations")

    payment = Payment.objects.create(
        user=damage.user,
        reservation=damage.reservation,
        damage_report=damage,
        amount=amount,
        status=PaymentStatus.PENDING,
        payment_method=PaymentMethod.CARD,
        paystack_reference=_new_reference("LASU_DMG"),
        transaction_reference="",
        metadata={
            "kind": "penalty_legacy_damage",
            "amount_kobo": naira_to_kobo(amount),
            "damage_id": damage.id,
        },
    )
    create_audit_log(user=request.user, action=f"penalty_payment_init_legacy:{payment.paystack_reference}", model_name="Payment")

    callback_url = get_paystack_verify_callback_url(request=request)

    try:
        init = initialize_transaction(
            email=payment.user.email or "no-reply@example.com",
            amount_kobo=naira_to_kobo(payment.amount),
            reference=payment.paystack_reference,
            callback_url=callback_url,
            metadata=payment.metadata,
        )
        payment.paystack_access_code = init.access_code
        payment.metadata = {**(payment.metadata or {}), "authorization_url": init.authorization_url}
        payment.save(update_fields=["paystack_access_code", "metadata"])
    except PaystackError as e:
        payment.metadata = {**(payment.metadata or {}), "paystack_init_error": str(e)}
        payment.save(update_fields=["metadata"])

    return render(
        request,
        "payments/start_payment.html",
        {
            "payment": payment,
            "reservation": payment.reservation,
            "callback_url": callback_url,
            "authorization_url": (payment.metadata or {}).get("authorization_url") or "",
            "amount_kobo": naira_to_kobo(payment.amount),
            "paystack_public_key": getattr(settings, "PAYSTACK_PUBLIC_KEY", "") or "",
            "paystack_configured": paystack_secret_configured(),
            "debug": settings.DEBUG,
        },
    )


@login_required
def start_penalty_payment(request, penalty_id: int):
    penalty = get_object_or_404(Penalty.objects.select_related("user", "reservation"), pk=penalty_id)
    if not _can_view_all(request.user) and penalty.user != request.user:
        return HttpResponse(status=403)

    if penalty.is_paid or penalty.is_forgiven:
        messages.info(request, "This penalty has already been settled.")
        return redirect("reservations:my_reservations")

    amount = penalty.amount or Decimal("0.00")
    if amount <= 0:
        messages.error(request, "This penalty has no payable amount.")
        return redirect("reservations:my_reservations")

    payment = Payment.objects.create(
        user=penalty.user,
        reservation=penalty.reservation,
        penalty=penalty,
        amount=amount,
        status=PaymentStatus.PENDING,
        payment_method=PaymentMethod.CARD,
        paystack_reference=_new_reference("LASU_PEN"),
        transaction_reference="",
        metadata={
            "kind": "penalty",
            "amount_kobo": naira_to_kobo(amount),
            "penalty_id": penalty.id,
        },
    )
    create_audit_log(user=request.user, action=f"penalty_payment_init:{payment.paystack_reference}", model_name="Payment")

    callback_url = get_paystack_verify_callback_url(request=request)
    try:
        init = initialize_transaction(
            email=payment.user.email or "no-reply@example.com",
            amount_kobo=naira_to_kobo(payment.amount),
            reference=payment.paystack_reference,
            callback_url=callback_url,
            metadata=payment.metadata,
        )
        payment.paystack_access_code = init.access_code
        payment.metadata = {**(payment.metadata or {}), "authorization_url": init.authorization_url}
        payment.save(update_fields=["paystack_access_code", "metadata"])
    except PaystackError as e:
        payment.metadata = {**(payment.metadata or {}), "paystack_init_error": str(e)}
        payment.save(update_fields=["metadata"])

    return render(
        request,
        "payments/start_payment.html",
        {
            "payment": payment,
            "reservation": payment.reservation,
            "callback_url": callback_url,
            "authorization_url": (payment.metadata or {}).get("authorization_url") or "",
            "amount_kobo": naira_to_kobo(payment.amount),
            "paystack_public_key": getattr(settings, "PAYSTACK_PUBLIC_KEY", "") or "",
            "paystack_configured": paystack_secret_configured(),
            "debug": settings.DEBUG,
        },
    )


def _redirect_payment_failed(*, payment: Payment, reference: str, reason: str) -> HttpResponseRedirect:
    tok = sign_failure_token(payment_id=payment.id, reference=reference, reason=reason)
    url = reverse("payments:payment_failed") + "?t=" + quote(tok, safe="")
    return HttpResponseRedirect(url)


@require_GET
def paystack_verify_redirect(request):
    """
    Paystack `callback_url` target: verify server-side, then redirect to /payments/success/ or /payments/failed/.
    """
    reference = (request.GET.get("reference") or "").strip()
    if not reference:
        return HttpResponseRedirect(reverse("payments:payment_failed") + "?e=missing_reference")

    payment = get_object_or_404(
        Payment.objects.select_related("reservation", "reservation__hall", "user"),
        paystack_reference=reference,
    )

    verification_payload: dict | None = None
    verified_paid = False
    secret_ok = paystack_secret_configured()

    if secret_ok:
        try:
            verification_payload = verify_transaction(reference=reference)
        except PaystackError as e:
            _mark_payment_failed(payment=payment, reason=str(e), payload={"error": str(e)})
            return _redirect_payment_failed(payment=payment, reference=reference, reason=str(e))

        st = (verification_payload.get("status") or "").lower()
        if st == "success" and amount_kobo_matches_payment(verify_data=verification_payload, payment=payment):
            verified_paid = True
        elif st == "success":
            _mark_payment_failed(
                payment=payment,
                reason="Paystack amount mismatch",
                payload=verification_payload,
            )
            return _redirect_payment_failed(
                payment=payment,
                reference=reference,
                reason="Charged amount did not match this booking.",
            )
        else:
            _mark_payment_failed(
                payment=payment,
                reason=f"Paystack status: {verification_payload.get('status')!r}",
                payload=verification_payload,
            )
            return _redirect_payment_failed(
                payment=payment,
                reference=reference,
                reason="Payment was not completed successfully.",
            )
    else:
        if settings.DEBUG and request.GET.get("success") == "1":
            verification_payload = {
                "status": "success",
                "amount": naira_to_kobo(payment.amount),
                "reference": reference,
            }
            verified_paid = True
        else:
            return _redirect_payment_failed(
                payment=payment,
                reference=reference,
                reason="Paystack is not configured; cannot verify payment.",
            )

    if verified_paid:
        audit_user = payment.user if not getattr(request.user, "is_authenticated", False) else request.user
        _finalize_paystack_payment(payment=payment, verification_payload=verification_payload, audit_user=audit_user)
        tok = sign_checkout_token(payment.id)
        return HttpResponseRedirect(reverse("payments:payment_success") + "?token=" + quote(tok, safe=""))

    return _redirect_payment_failed(
        payment=payment,
        reference=reference,
        reason="Payment verification did not complete.",
    )


@require_GET
def paystack_callback(request):
    """Legacy Paystack callback path: forwards to /payments/verify/ with the same query string."""
    target = get_paystack_verify_callback_url(request=request)
    q = request.GET.urlencode()
    if q:
        sep = "&" if "?" in target else "?"
        return HttpResponseRedirect(f"{target}{sep}{q}")
    return HttpResponseRedirect(target)


@require_GET
def payment_success(request):
    token = (request.GET.get("token") or "").strip()
    pid = unsign_checkout_token(token)
    if pid is None:
        messages.warning(request, "Invalid or expired payment confirmation link.")
        return redirect("hall:home")
    payment = get_object_or_404(
        Payment.objects.select_related("reservation", "reservation__hall", "user"),
        pk=pid,
    )
    return render(request, "payments/payment_success.html", {"payment": payment})


@require_GET
def payment_failed(request):
    reason = "Payment could not be completed."
    payment = None
    t = (request.GET.get("t") or "").strip()
    if t:
        unpacked = unsign_failure_token(t)
        if unpacked:
            pid, _ref, reason = unpacked
            payment = (
                Payment.objects.select_related("reservation", "reservation__hall", "user")
                .filter(pk=pid)
                .first()
            )
    elif request.GET.get("e") == "missing_reference":
        reason = "Missing payment reference from Paystack."
    return render(request, "payments/payment_failed.html", {"payment": payment, "reason": reason})


@login_required
def invoice_pdf(request, pk: int):
    payment = get_object_or_404(Payment.objects.select_related("reservation", "user", "damage_report", "penalty"), pk=pk)
    if not _can_view_all(request.user) and payment.user != request.user:
        return HttpResponse(status=403)
    pdf_bytes = build_payment_invoice_pdf(payment=payment, request=request)
    resp = HttpResponse(pdf_bytes, content_type="application/pdf")
    resp["Content-Disposition"] = f'attachment; filename="invoice_{payment.id}.pdf"'
    return resp


@login_required
def paystack_initialize_reservation(request, reservation_id: int):
    """
    Initialize Paystack transaction for a reservation.
    Returns JSON: {authorization_url, reference, access_code, payment_id}
    """
    if request.method != "POST":
        return JsonResponse({"detail": "Method not allowed"}, status=405)

    reservation = get_object_or_404(Reservation.objects.select_related("hall", "user"), pk=reservation_id)
    if not _can_view_all(request.user) and reservation.user != request.user:
        return JsonResponse({"detail": "Forbidden"}, status=403)

    coupon_code = (request.POST.get("coupon_code") or "").strip().upper()
    if coupon_code:
        coupon = Coupon.objects.filter(code__iexact=coupon_code).first()
        if not coupon or not coupon.is_valid():
            return JsonResponse({"detail": "Invalid/expired coupon."}, status=400)
        reservation.coupon = coupon
        reservation.save(update_fields=["coupon"])
        coupon.used_count = models.F("used_count") + 1
        coupon.save(update_fields=["used_count"])

    amount = reservation.total_cost or Decimal("0.00")
    if amount <= 0:
        return JsonResponse({"detail": "Reservation has no payable amount."}, status=400)

    # Reuse an existing pending payment if present
    payment = (
        Payment.objects.filter(reservation=reservation, user=reservation.user, status=PaymentStatus.PENDING)
        .order_by("-created_at")
        .first()
    )
    if payment is None:
        payment = Payment.objects.create(
            user=reservation.user,
            reservation=reservation,
            amount=amount,
            status=PaymentStatus.PENDING,
            payment_method=PaymentMethod.CARD,
            paystack_reference=_new_reference("LASU_RES"),
            transaction_reference="",
            metadata={
                "kind": "reservation",
                "amount_kobo": naira_to_kobo(amount),
                "reservation_id": reservation.id,
                "reservation_reference": reservation.booking_reference,
            },
        )
        create_audit_log(user=request.user, action=f"payment_init_api:{payment.paystack_reference}", model_name="Payment")

    callback_url = get_paystack_verify_callback_url(request=request)
    try:
        init = initialize_transaction(
            email=payment.user.email or "no-reply@example.com",
            amount_kobo=naira_to_kobo(payment.amount),
            reference=payment.paystack_reference,
            callback_url=callback_url,
            metadata=payment.metadata,
        )
    except PaystackError as e:
        payment.metadata = {**(payment.metadata or {}), "paystack_init_error": str(e)}
        payment.save(update_fields=["metadata"])
        return JsonResponse({"detail": str(e)}, status=400)

    payment.paystack_access_code = init.access_code
    payment.metadata = {**(payment.metadata or {}), "authorization_url": init.authorization_url}
    payment.save(update_fields=["paystack_access_code", "metadata"])

    return JsonResponse(
        {
            "payment_id": payment.id,
            "authorization_url": init.authorization_url,
            "reference": init.reference,
            "access_code": init.access_code,
        }
    )


@login_required
def paystack_verify(request):
    """
    Verify a Paystack transaction by reference.
    POST JSON or form: reference=...
    """
    if request.method != "POST":
        return JsonResponse({"detail": "Method not allowed"}, status=405)

    reference = (request.POST.get("reference") or "").strip()
    if not reference and request.headers.get("Content-Type", "").startswith("application/json"):
        try:
            import json

            body = json.loads(request.body.decode("utf-8") or "{}")
            reference = (body.get("reference") or "").strip()
        except Exception:
            reference = ""

    if not reference:
        return JsonResponse({"detail": "reference is required"}, status=400)

    payment = get_object_or_404(Payment.objects.select_related("reservation", "user", "damage_report", "penalty"), paystack_reference=reference)
    if not _can_view_all(request.user) and payment.user != request.user:
        return JsonResponse({"detail": "Forbidden"}, status=403)

    try:
        data = verify_transaction(reference=reference)
    except PaystackError as e:
        return JsonResponse({"detail": str(e)}, status=400)

    if (data.get("status") or "").lower() != "success":
        return JsonResponse({"detail": "Payment not successful", "paystack": data}, status=400)

    if not amount_kobo_matches_payment(verify_data=data, payment=payment):
        return JsonResponse({"detail": "Paystack amount does not match this payment record."}, status=400)

    if payment.status != PaymentStatus.PAID:
        _finalize_paystack_payment(
            payment=payment,
            verification_payload=data,
            audit_user=request.user,
        )

    return JsonResponse(
        {
            "paid": payment.status == PaymentStatus.PAID,
            "payment_id": payment.id,
            "reservation_id": payment.reservation_id,
            "reservation_status": getattr(payment.reservation, "status", None),
            "reference": payment.paystack_reference,
        }
    )
