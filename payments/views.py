"""Страницы баланса и пополнения (USDT TRC-20)."""

from datetime import timedelta
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ImproperlyConfigured
from django.db import transaction
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from payments.models import Balance, DepositAddress, Invoice
from payments.services import hd


@login_required
@require_GET
def wallet(request):
    """Баланс, история пополнений и кнопка «Пополнить»."""
    balance = Balance.for_user(request.user)
    history = Invoice.objects.filter(user=request.user).order_by("-created_at")[:20]
    return render(
        request,
        "payments/wallet.html",
        {"balance": balance, "history": history, "enabled": settings.PAYMENTS_ENABLED},
    )


@login_required
@require_GET
def topup_page(request):
    return render(request, "payments/create.html", {"enabled": settings.PAYMENTS_ENABLED})


def _topup_error(request, message, status):
    return render(
        request,
        "payments/create.html",
        {"enabled": settings.PAYMENTS_ENABLED, "error": message},
        status=status,
    )


@login_required
@require_POST
def topup_create(request):
    if not settings.PAYMENTS_ENABLED:
        return _topup_error(request, "Пополнение криптовалютой временно недоступно.", 503)

    raw = (request.POST.get("amount") or "").replace(",", ".").strip()
    if len(raw) > 32:
        return _topup_error(request, "Некорректная сумма.", 400)
    try:
        amount = Decimal(raw)
    except (InvalidOperation, ValueError):
        return _topup_error(request, "Некорректная сумма.", 400)
    if not amount.is_finite():
        return _topup_error(request, "Некорректная сумма.", 400)
    if amount <= 0:
        return _topup_error(request, "Сумма должна быть больше нуля.", 400)

    max_amount = Decimal(settings.PAYMENTS_MAX_INVOICE_AMOUNT)
    if amount > max_amount:
        return _topup_error(request, f"Максимальная сумма — {max_amount} USDT.", 400)
    if amount != amount.quantize(Decimal("0.000001")):
        return _topup_error(request, "Введите сумму с точностью до шести знаков после запятой.", 400)

    try:
        with transaction.atomic():
            deposit = DepositAddress.objects.create()
            invoice = Invoice.objects.create(
                user=request.user,
                description="Пополнение баланса",
                deposit=deposit,
                address=hd.deposit_address(deposit.pk),
                amount_expected=amount,
                status=Invoice.Status.PENDING,
                expires_at=timezone.now() + timedelta(minutes=settings.PAYMENTS_INVOICE_TTL_MINUTES),
            )
    except (ImproperlyConfigured, ValueError):
        return _topup_error(request, "Кошелёк для пополнения не настроен.", 503)
    return redirect("invoice_detail", invoice_id=invoice.id)


@login_required
@require_GET
@never_cache
def invoice_detail(request, invoice_id):
    invoice = get_object_or_404(Invoice, pk=invoice_id, user=request.user)
    can_pay = (settings.PAYMENTS_ENABLED and invoice.deposit_id and invoice.is_open
               and invoice.expires_at >= timezone.now())
    return render(
        request,
        "payments/pay.html",
        {"invoice": invoice, "can_pay": can_pay},
    )


@login_required
@require_GET
@never_cache
def invoice_status(request, invoice_id):
    invoice = get_object_or_404(Invoice, pk=invoice_id, user=request.user)
    return JsonResponse(
        {
            "status": invoice.status,
            "is_paid": invoice.is_paid,
            "amount_received": invoice.amount_received_text,
            "confirmations": invoice.confirmations,
        }
    )


@login_required
@require_GET
@never_cache
def invoice_qr(request, invoice_id):
    import qrcode
    from io import BytesIO

    invoice = get_object_or_404(Invoice, pk=invoice_id, user=request.user)
    if (not settings.PAYMENTS_ENABLED or not invoice.deposit_id or not invoice.is_open
            or invoice.expires_at < timezone.now()):
        raise Http404
    image = qrcode.make(invoice.address)
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return HttpResponse(buffer.getvalue(), content_type="image/png")
