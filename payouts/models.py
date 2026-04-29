import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.utils import timezone


class Merchant(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="merchant_profile",
        null=True,
        blank=True,
    )
    name = models.CharField(max_length=255)
    email = models.EmailField(unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class BankAccount(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        DISABLED = "disabled", "Disabled"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    merchant = models.ForeignKey(
        "Merchant", on_delete=models.CASCADE, related_name="bank_accounts"
    )

    bank_name = models.CharField(max_length=120)
    account_holder_name = models.CharField(max_length=255)
    account_last4 = models.CharField(max_length=4)
    ifsc = models.CharField(max_length=11)

    
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.ACTIVE
    )

    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.bank_name} ending {self.account_last4}"


class Payout(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        PROCESSING = "processing", "Processing"
        COMPLETED = "completed", "Completed"
        FAILED = "failed", "Failed"

    ALLOWED_TRANSITIONS = {
        Status.PENDING: {Status.PROCESSING},
        Status.PROCESSING: {Status.COMPLETED, Status.FAILED},
        Status.COMPLETED: set(),
        Status.FAILED: set(),
    }

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    merchant = models.ForeignKey(
        Merchant, on_delete=models.PROTECT, related_name="payouts"
    )
    bank_account = models.ForeignKey(
        BankAccount, on_delete=models.PROTECT, related_name="payouts"
    )
    amount_paise = models.BigIntegerField()
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.PENDING
    )
    attempt_count = models.PositiveSmallIntegerField(default=0)
    next_retry_at = models.DateTimeField(null=True, blank=True)
    processing_started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    failed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [
            models.Index(fields=["merchant", "-created_at"]),
            models.Index(fields=["status", "next_retry_at"]),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(amount_paise__gt=0), name="payout_amount_positive"
            ),
        ]

    def clean_transition(self, new_status):
        if new_status not in self.ALLOWED_TRANSITIONS[self.status]:
            raise ValidationError(
                f"Illegal payout transition: {self.status} -> {new_status}"
            )

    def mark_status(self, new_status):
        self.clean_transition(new_status)
        self.status = new_status
        now = timezone.now()
        if new_status == self.Status.PROCESSING:
            self.processing_started_at = now
        elif new_status == self.Status.COMPLETED:
            self.completed_at = now
        elif new_status == self.Status.FAILED:
            self.failed_at = now

    def __str__(self):
        return f"{self.id} {self.status} {self.amount_paise}"


class LedgerEntry(models.Model):
    class EntryType(models.TextChoices):
        CUSTOMER_PAYMENT = "customer_payment", "Customer payment"
        PAYOUT_HOLD = "payout_hold", "Payout hold"
        PAYOUT_RELEASE = "payout_release", "Payout release"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    merchant = models.ForeignKey(
        Merchant, on_delete=models.PROTECT, related_name="ledger_entries"
    )
    payout = models.ForeignKey(
        Payout,
        on_delete=models.PROTECT,
        related_name="ledger_entries",
        null=True,
        blank=True,
    )
    entry_type = models.CharField(max_length=30, choices=EntryType.choices)
    amount_paise = models.BigIntegerField()
    description = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=["merchant", "-created_at"]),
            models.Index(fields=["payout", "entry_type"]),
        ]
        constraints = [
            models.CheckConstraint(
                condition=~Q(amount_paise=0), name="ledger_amount_not_zero"
            ),
            models.CheckConstraint(
                condition=(
                    Q(entry_type="customer_payment", amount_paise__gt=0)
                    | Q(entry_type="payout_release", amount_paise__gt=0)
                    | Q(entry_type="payout_hold", amount_paise__lt=0)
                ),
                name="ledger_entry_type_matches_amount_sign",
            ),
        ]

    def __str__(self):
        return f"{self.merchant_id} {self.entry_type} {self.amount_paise}"


class IdempotencyRecord(models.Model):
    class Status(models.TextChoices):
        IN_PROGRESS = "in_progress", "In progress"
        COMPLETED = "completed", "Completed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    merchant = models.ForeignKey(
        Merchant, on_delete=models.CASCADE, related_name="idempotency_records"
    )
    key = models.UUIDField()
    request_hash = models.CharField(max_length=64)
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.IN_PROGRESS
    )
    response_status_code = models.PositiveSmallIntegerField(null=True, blank=True)
    response_body = models.JSONField(null=True, blank=True)
    expires_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["merchant", "key"], name="unique_idempotency_key_per_merchant"
            ),
        ]
        indexes = [
            models.Index(fields=["merchant", "key"]),
            models.Index(fields=["expires_at"]),
        ]

    def __str__(self):
        return f"{self.merchant_id} {self.key}"
