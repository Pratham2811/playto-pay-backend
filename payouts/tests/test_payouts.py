import uuid
from concurrent.futures import ThreadPoolExecutor

from django.contrib.auth import get_user_model
from django.db import close_old_connections
from django.test import TransactionTestCase, override_settings
from rest_framework.test import APIClient

from payouts.models import BankAccount, LedgerEntry, Merchant, Payout


@override_settings(CELERY_TASK_ALWAYS_EAGER=True)
class PayoutApiTests(TransactionTestCase):
    reset_sequences = True

    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user(username="merchant", password="password123")
        self.merchant = Merchant.objects.create(
            user=self.user,
            name="Test Merchant",
            email="merchant@example.com",
        )
        self.bank_account = BankAccount.objects.create(
            merchant=self.merchant,
            bank_name="HDFC Bank",
            account_holder_name="Test Merchant",
            account_last4="4242",
            ifsc="HDFC0001234",
        )
        LedgerEntry.objects.create(
            merchant=self.merchant,
            entry_type=LedgerEntry.EntryType.CUSTOMER_PAYMENT,
            amount_paise=10000,
        )

    def authenticated_client(self):
        client = APIClient()
        response = client.post(
            "/api/v1/auth/login/",
            {"username": "merchant", "password": "password123"},
            format="json",
        )
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {response.data['access']}")
        return client

    def test_idempotency_replays_same_response(self):
        client = self.authenticated_client()
        key = str(uuid.uuid4())
        payload = {"amount_paise": 6000, "bank_account_id": str(self.bank_account.id)}

        first = client.post("/api/v1/payouts/", payload, format="json", HTTP_IDEMPOTENCY_KEY=key)
        second = client.post("/api/v1/payouts/", payload, format="json", HTTP_IDEMPOTENCY_KEY=key)

        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 201)
        self.assertEqual(first.data, second.data)
        self.assertEqual(Payout.objects.count(), 1)

    def test_concurrent_payouts_cannot_overdraw(self):
        key_one = str(uuid.uuid4())
        key_two = str(uuid.uuid4())
        payload = {"amount_paise": 6000, "bank_account_id": str(self.bank_account.id)}

        def create(key):
            try:
                client = self.authenticated_client()
                return client.post("/api/v1/payouts/", payload, format="json", HTTP_IDEMPOTENCY_KEY=key).status_code
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as pool:
            statuses = list(pool.map(create, [key_one, key_two]))

        self.assertEqual(statuses.count(201), 1)
        self.assertEqual(statuses.count(400), 1)
        self.assertEqual(Payout.objects.count(), 1)
