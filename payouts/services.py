import hashlib
import json
from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q, Sum
from django.db.models.functions import Coalesce
from django.utils import timezone
from rest_framework import status

from .models import BankAccount, IdempotencyRecord, LedgerEntry, Merchant, Payout


def canonical_request_hash(data):
    encoded = json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def get_merchant_for_user(user):
    return user.merchant_profile


def get_balance(merchant):
    available = merchant.ledger_entries.aggregate(
        balance=Coalesce(Sum("amount_paise"), 0)
    )["balance"]
    held = merchant.ledger_entries.filter(
        entry_type=LedgerEntry.EntryType.PAYOUT_HOLD,
        payout__status__in=[Payout.Status.PENDING, Payout.Status.PROCESSING],
    ).aggregate(balance=Coalesce(Sum("amount_paise"), 0))["balance"]
    return {
        "available_balance_paise": available,
        "held_balance_paise": abs(held),
    }


def serialize_payout(payout):
    return {
        "id": str(payout.id),
        "amount_paise": payout.amount_paise,
        "status": payout.status,
        "bank_account_id": str(payout.bank_account_id),
        "attempt_count": payout.attempt_count,
        "created_at": payout.created_at.isoformat(),
        "updated_at": payout.updated_at.isoformat(),
    }


def create_payout(*, merchant_id, idempotency_key, payload):
    request_hash = canonical_request_hash(payload)
    now = timezone.now()

    with transaction.atomic():
        merchant = Merchant.objects.select_for_update().get(id=merchant_id)

        idem = (
            IdempotencyRecord.objects.select_for_update()
            .filter(merchant=merchant, key=idempotency_key)
            .first()
        )
        if idem and idem.expires_at > now:
            if idem.request_hash != request_hash:
                body = {"detail": "Idempotency key reused with a different request body."}
                return body, status.HTTP_409_CONFLICT
            if idem.status == IdempotencyRecord.Status.COMPLETED:
                return idem.response_body, idem.response_status_code
            return {"detail": "Request with this idempotency key is still in progress."}, 409
        if idem:
            idem.delete()

        idem = IdempotencyRecord.objects.create(
            merchant=merchant,
            key=idempotency_key,
            request_hash=request_hash,
            expires_at=now + timedelta(hours=24),
        )

        amount_paise = int(payload.get("amount_paise", 0))
        bank_account_id = payload.get("bank_account_id")

        if amount_paise <= 0:
            body = {"detail": "amount_paise must be positive."}
            return _store_idempotent_response(idem, body, 400)

        try:
            bank_account = BankAccount.objects.get(
                id=bank_account_id,
                merchant=merchant,
                status=BankAccount.Status.ACTIVE,
            )
        except (BankAccount.DoesNotExist, ValidationError):
            body = {"detail": "Active bank account not found."}
            return _store_idempotent_response(idem, body, 400)

        balance = get_balance(merchant)
        if balance["available_balance_paise"] < amount_paise:
            body = {"detail": "Insufficient available balance.", "balance": balance}
            return _store_idempotent_response(idem, body, 400)

        payout = Payout.objects.create(
            merchant=merchant,
            bank_account=bank_account,
            amount_paise=amount_paise,
        )
        LedgerEntry.objects.create(
            merchant=merchant,
            payout=payout,
            entry_type=LedgerEntry.EntryType.PAYOUT_HOLD,
            amount_paise=-amount_paise,
            description="Funds held for payout",
        )

        body = {"payout": serialize_payout(payout), "balance": get_balance(merchant)}
        transaction.on_commit(lambda: _enqueue_payout_processor())
        return _store_idempotent_response(idem, body, 201)


def fail_payout_and_release(payout):
    payout.mark_status(Payout.Status.FAILED)
    payout.save(update_fields=["status", "failed_at", "updated_at"])
    already_released = payout.ledger_entries.filter(
        entry_type=LedgerEntry.EntryType.PAYOUT_RELEASE
    ).exists()
    if not already_released:
        LedgerEntry.objects.create(
            merchant=payout.merchant,
            payout=payout,
            entry_type=LedgerEntry.EntryType.PAYOUT_RELEASE,
            amount_paise=payout.amount_paise,
            description="Funds released after payout failure",
        )


def _store_idempotent_response(idem, body, status_code):
    idem.status = IdempotencyRecord.Status.COMPLETED
    idem.response_body = body
    idem.response_status_code = status_code
    idem.save(update_fields=["status", "response_body", "response_status_code", "updated_at"])
    return body, status_code


def _enqueue_payout_processor():
    from .tasks import process_pending_payouts

    try:
        process_pending_payouts.delay()
    except Exception:
        pass
