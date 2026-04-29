import uuid

from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from .models import BankAccount, LedgerEntry, Payout
from .services import create_payout, get_balance, get_merchant_for_user, serialize_payout


@api_view(["GET"])
@permission_classes([AllowAny])
def health_check(request):
    return Response({"status": "ok", "service": "playto-payout-engine"})


@api_view(["GET"])
def me(request):
    merchant = get_merchant_for_user(request.user)
    return Response({
        "user": {
            "id": request.user.id,
            "username": request.user.username,
            "email": request.user.email,
        },
        "merchant": {
            "id": str(merchant.id),
            "name": merchant.name,
            "email": merchant.email,
        },
    })


@api_view(["GET"])
def balance(request):
    merchant = get_merchant_for_user(request.user)
    return Response(get_balance(merchant))


@api_view(["GET"])
def bank_accounts(request):
    merchant = get_merchant_for_user(request.user)
    accounts = merchant.bank_accounts.order_by("-created_at")
    return Response({
        "bank_accounts": [
            {
                "id": str(account.id),
                "bank_name": account.bank_name,
                "account_holder_name": account.account_holder_name,
                "account_last4": account.account_last4,
                "ifsc": account.ifsc,
                "status": account.status,
            }
            for account in accounts
        ]
    })


@api_view(["GET"])
def ledger_entries(request):
    merchant = get_merchant_for_user(request.user)
    entries = merchant.ledger_entries.order_by("-created_at")[:20]
    return Response({
        "ledger_entries": [
            {
                "id": str(entry.id),
                "entry_type": entry.entry_type,
                "amount_paise": entry.amount_paise,
                "description": entry.description,
                "payout_id": str(entry.payout_id) if entry.payout_id else None,
                "created_at": entry.created_at.isoformat(),
            }
            for entry in entries
        ]
    })


@api_view(["GET", "POST"])
def payouts(request):
    merchant = get_merchant_for_user(request.user)

    if request.method == "GET":
        rows = merchant.payouts.order_by("-created_at")[:50]
        return Response({"payouts": [serialize_payout(payout) for payout in rows]})

    raw_key = request.headers.get("Idempotency-Key")
    if not raw_key:
        return Response({"detail": "Idempotency-Key header is required."}, status=400)
    try:
        idempotency_key = uuid.UUID(raw_key)
    except ValueError:
        return Response({"detail": "Idempotency-Key must be a UUID."}, status=400)

    body, status_code = create_payout(
        merchant_id=merchant.id,
        idempotency_key=idempotency_key,
        payload=request.data,
    )
    return Response(body, status=status_code)
