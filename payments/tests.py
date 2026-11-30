"""Тесты кошелька: деривация, баланс, пополнение и сверка оплаты."""

from datetime import timedelta
from decimal import Decimal
from unittest import mock

from django.conf import settings
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from founder.models import User
from payments.models import Balance, DepositAddress, Invoice
from payments.services import checker, hd

# Эталон: тестовый мнемоник «abandon…about», путь m/44'/195'/0'/0.
# Значения один раз посчитаны bip-utils и зафиксированы — тесты не требуют крипто-библиотек.
TEST_XPUB = ("xpub6EuK4CZWW5urEHdwAVDdDw327danAtccFcrXYvgf1DHrPXRwErt36xStQ2PNhn4hpwzPbzJ8p"
             "JVpewgChRnSs59q5Ay61GCfQZKUe71gbLq")
TEST_ADDRESSES = ["TUEZSdKsoDHQMeZwihtdoBiN46zxhGWYdH", "TSeJkUh4Qv67VNFwY8LaAxERygNdy6NQZK",
                  "TYJPRrdB5APNeRs4R7fYZSwW3TcrTKw2gx"]
TEST_ADDRESS = TEST_ADDRESSES[0]


@override_settings(PAYMENTS_XPUB=TEST_XPUB, PAYMENTS_RECEIVE_INDEX=0)
class DerivationTests(TestCase):
    def test_keccak256_matches_the_known_vector(self):
        self.assertEqual(
            hd.keccak256(b"").hex(),
            "c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470",
        )

    def test_xpub_derivation_matches_known_addresses(self):
        for index, expected in enumerate(TEST_ADDRESSES):
            self.assertEqual(hd.derive_tron_address(index), expected)

    def test_receiving_address_is_index_0(self):
        self.assertEqual(hd.receiving_address(), TEST_ADDRESS)

    @override_settings(PAYMENTS_XPUB="")
    def test_missing_xpub_is_a_clear_error(self):
        from django.core.exceptions import ImproperlyConfigured

        with self.assertRaises(ImproperlyConfigured):
            hd.receiving_address()


class FormatTests(TestCase):
    def test_invoice_amount_text(self):
        self.assertEqual(Invoice(amount_expected=Decimal("0.500000")).amount_expected_text, "0.5")
        self.assertEqual(Invoice(amount_expected=Decimal("1000.000000")).amount_expected_text, "1000")

    def test_balance_amount_text(self):
        self.assertEqual(Balance(amount=Decimal("12.300000")).amount_text, "12.3")


@override_settings(
    PAYMENTS_XPUB=TEST_XPUB,
    PAYMENTS_RECEIVE_INDEX=0,
    PAYMENTS_ENABLED=True,
    PAYMENTS_REQUIRED_CONFIRMATIONS=19,
)
class TopUpViewTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="paytester", email="paytester@example.com", password="x"
        )
        self.client.force_login(self.user)

    def test_wallet_requires_login(self):
        self.client.logout()
        self.assertEqual(self.client.get("/pay/").status_code, 302)

    def test_wallet_shows_balance(self):
        resp = self.client.get("/pay/")
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "wallet-chip")
        self.assertContains(resp, "USDT:")

    def test_each_invoice_uses_its_own_deposit_address(self):
        resp = self.client.post("/pay/topup/new/", {"amount": "10"})
        self.assertEqual(resp.status_code, 302)
        invoice = Invoice.objects.get()
        self.assertEqual(invoice.address, hd.deposit_address(invoice.deposit_id))
        self.assertNotIn(invoice.address, TEST_ADDRESSES)
        self.assertEqual(invoice.amount_expected, Decimal("10"))
        self.assertEqual(invoice.user, self.user)
        self.assertContains(self.client.get(resp["Location"]), invoice.address)
        self.client.post("/pay/topup/new/", {"amount": "10"})
        self.assertEqual(Invoice.objects.values("address").distinct().count(), 2)

    def test_invoice_endpoints_are_private_to_the_owner(self):
        self.client.post("/pay/topup/new/", {"amount": "10"})
        invoice = Invoice.objects.get()
        urls = [reverse(name, args=[invoice.pk]) for name in ("invoice_detail", "invoice_status", "invoice_qr")]
        for url in urls:
            self.assertEqual(self.client.get(url).status_code, 200)
        other = User.objects.create_user("other", email="other@example.test")
        self.client.force_login(other)
        for url in urls:
            self.assertEqual(self.client.get(url).status_code, 404)

    def test_bad_amount_rejected(self):
        for value in ("not-a-number", "NaN", "Infinity", "0.1234567"):
            with self.subTest(value=value):
                resp = self.client.post("/pay/topup/new/", {"amount": value})
                self.assertEqual(resp.status_code, 400)
        self.assertEqual(Invoice.objects.count(), 0)

    def test_amount_over_max_rejected(self):
        resp = self.client.post("/pay/topup/new/", {"amount": "100000"})
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(Invoice.objects.count(), 0)


@override_settings(
    PAYMENTS_XPUB=TEST_XPUB,
    PAYMENTS_RECEIVE_INDEX=0,
    PAYMENTS_ENABLED=True,
    PAYMENTS_REQUIRED_CONFIRMATIONS=19,
)
class CheckerTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="u1", email="u1@example.com", password="x")

    def _make_invoice(self, amount="10", *, legacy=False):
        deposit = None if legacy else DepositAddress.objects.create()
        return Invoice.objects.create(
            user=self.user,
            amount_expected=Decimal(amount),
            address=hd.deposit_address(deposit.pk) if deposit else TEST_ADDRESS,
            deposit=deposit,
            status=Invoice.Status.PENDING,
            created_at=timezone.now() - timedelta(minutes=5),
            expires_at=timezone.now() + timedelta(minutes=30),
        )

    def _patch(self, invoice, *, value, age_seconds):
        ts = int((timezone.now() - timedelta(seconds=age_seconds)).timestamp() * 1000)
        return mock.patch.object(
            checker.tron,
            "fetch_incoming_usdt",
            return_value=[
                {"to": invoice.address, "value": str(value), "transaction_id": "a" * 64,
                 "block_timestamp": ts, "type": "Transfer",
                 "token_info": {"address": settings.PAYMENTS_USDT_CONTRACT, "decimals": 6}}
            ],
        )

    def test_credits_balance_after_enough_confirmations(self):
        invoice = self._make_invoice()
        with self._patch(invoice, value=10 * 10**6, age_seconds=120):
            stats = checker.check_all()
        invoice.refresh_from_db()
        self.assertEqual(invoice.status, Invoice.Status.PAID)
        self.assertEqual(Balance.for_user(self.user).amount, Decimal("10"))
        self.assertEqual(stats["paid"], 1)

    def test_no_credit_before_confirmations(self):
        invoice = self._make_invoice()
        with self._patch(invoice, value=10 * 10**6, age_seconds=10):
            checker.check_all()
        self.assertEqual(Balance.for_user(self.user).amount, Decimal("0"))

    def test_no_double_credit(self):
        invoice = self._make_invoice()
        with self._patch(invoice, value=10 * 10**6, age_seconds=200):
            checker.check_all()
            checker.check_all()
        self.assertEqual(Balance.for_user(self.user).amount, Decimal("10"))

    def test_credit_failure_leaves_the_transfer_available_for_retry(self):
        invoice = self._make_invoice()
        with self._patch(invoice, value=10 * 10**6, age_seconds=120):
            with mock.patch.object(Balance, "for_user", side_effect=RuntimeError("balance unavailable")):
                with self.assertRaises(RuntimeError):
                    checker.check_all()
            invoice.refresh_from_db()
            self.assertEqual(invoice.status, Invoice.Status.PENDING)
            self.assertIsNone(DepositAddress.objects.get(pk=invoice.deposit_id).txid)
            self.assertEqual(checker.check_all()["paid"], 1)
        self.assertEqual(Balance.for_user(self.user).amount, Decimal("10"))

    def test_transfer_must_match_amount_and_invoice_time(self):
        invoice = self._make_invoice()
        for value, age in ((11 * 10**6, 120), (10 * 10**6, 600)):
            with self._patch(invoice, value=value, age_seconds=age):
                self.assertEqual(checker.check_all()["paid"], 0)

    def test_legacy_invoice_stays_available_for_manual_review(self):
        invoice = self._make_invoice(legacy=True)
        with self._patch(invoice, value=10 * 10**6, age_seconds=120) as fetch:
            self.assertEqual(checker.check_all()["paid"], 0)
        fetch.assert_not_called()
        invoice.refresh_from_db()
        self.assertEqual(invoice.status, Invoice.Status.PENDING)

    def test_late_indexing_of_an_on_time_transfer_is_reconciled(self):
        invoice = self._make_invoice()
        invoice.expires_at = timezone.now() - timedelta(seconds=60)
        invoice.save(update_fields=["expires_at"])
        with self._patch(invoice, value=10 * 10**6, age_seconds=120):
            self.assertEqual(checker.check_all()["paid"], 1)

    @override_settings(PAYMENTS_ENABLED=False)
    def test_disabled_poller_does_not_fetch_or_credit(self):
        invoice = self._make_invoice()
        with self._patch(invoice, value=10 * 10**6, age_seconds=120) as fetch:
            self.assertEqual(checker.check_all()["paid"], 0)
        fetch.assert_not_called()
