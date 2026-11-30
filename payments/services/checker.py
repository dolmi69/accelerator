"""Reconcile confirmed USDT payments to dedicated deposit addresses."""

import re
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import F
from django.utils import timezone

from payments.models import Balance, DepositAddress, Invoice
from payments.services import tron

OPEN_FOR_RECONCILIATION = (Invoice.Status.PENDING, Invoice.Status.EXPIRED)
# A transfer sent before expiration can be indexed after the invoice expires.
INDEXING_GRACE = timedelta(hours=24)
TX_ID_RE = re.compile(r"[0-9a-fA-F]{64}")
VALUE_RE = re.compile(r"[0-9]{1,18}")


def _matching_transfer(event, invoice, now):
    if not isinstance(event, dict) or event.get("type") != "Transfer" or event.get("to") != invoice.address:
        return None
    token = event.get("token_info")
    if (not isinstance(token, dict) or token.get("address") != settings.PAYMENTS_USDT_CONTRACT
            or token.get("decimals") != tron.USDT_DECIMALS):
        return None
    txid = event.get("transaction_id")
    raw_value = event.get("value")
    stamp = event.get("block_timestamp")
    if (not isinstance(txid, str) or not TX_ID_RE.fullmatch(txid)
            or not isinstance(raw_value, str) or not VALUE_RE.fullmatch(raw_value)
            or type(stamp) is not int or not 0 < stamp <= int(now.timestamp() * 1000)):
        return None
    sent_at = datetime.fromtimestamp(stamp / 1000, tz=UTC)
    value = Decimal(raw_value).scaleb(-tron.USDT_DECIMALS)
    if not invoice.created_at <= sent_at <= invoice.expires_at or value != invoice.amount_expected:
        return None
    confirmations = int((now - sent_at).total_seconds() // tron.TRON_BLOCK_SECONDS)
    if confirmations < settings.PAYMENTS_REQUIRED_CONFIRMATIONS:
        return None
    return txid.lower(), value, confirmations


def _credit(invoice, transfer, now):
    txid, amount, confirmations = transfer
    try:
        with transaction.atomic():
            if Invoice.objects.filter(txid=txid).exists():
                return False
            claimed = DepositAddress.objects.filter(pk=invoice.deposit_id, txid__isnull=True).update(txid=txid)
            if not claimed:
                return False
            current = Invoice.objects.select_for_update().filter(pk=invoice.pk, user__isnull=False,
                txid="", status__in=OPEN_FOR_RECONCILIATION).first()
            if current is None:
                transaction.set_rollback(True)
                return False
            balance = Balance.for_user(current.user)
            Balance.objects.filter(pk=balance.pk).update(amount=F("amount") + amount, updated_at=now)
            Invoice.objects.filter(pk=current.pk).update(txid=txid, amount_received=amount,
                confirmations=confirmations, status=Invoice.Status.PAID, paid_at=now)
    except IntegrityError:
        if DepositAddress.objects.filter(txid=txid).exists():
            return False
        raise
    return True


def check_all() -> dict:
    """Check confirmed deposits and return counters for this pass."""
    stats = {"checked": 0, "paid": 0, "errors": 0}
    if not settings.PAYMENTS_ENABLED:
        return stats

    now = timezone.now()
    Invoice.objects.filter(status=Invoice.Status.PENDING, expires_at__lt=now).update(status=Invoice.Status.EXPIRED)
    invoices = Invoice.objects.filter(
        status__in=OPEN_FOR_RECONCILIATION, deposit__isnull=False, user__isnull=False,
        txid="", expires_at__gte=now - INDEXING_GRACE,
    ).order_by("created_at")
    for invoice in invoices.iterator():
        stats["checked"] += 1
        try:
            transfers = tron.fetch_incoming_usdt(invoice.address)
        except tron.TronGridError:
            stats["errors"] += 1
            continue

        for event in reversed(transfers):
            transfer = _matching_transfer(event, invoice, now)
            if transfer and _credit(invoice, transfer, now):
                stats["paid"] += 1
                break
    return stats
