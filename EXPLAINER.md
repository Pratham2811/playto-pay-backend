# EXPLAINER

## 1. The Ledger

Balance query:

```python
available = merchant.ledger_entries.aggregate(
    balance=Coalesce(Sum("amount_paise"), 0)
)["balance"]
```

Ledger entries are signed paise amounts. Customer payments and payout releases are positive. Payout holds are negative. I modeled it this way so the displayed balance is derived from immutable money movement rows instead of trusting a mutable balance column.

## 2. The Lock

```python
merchant = Merchant.objects.select_for_update().get(id=merchant_id)
```

This runs inside `transaction.atomic()` in `create_payout`. PostgreSQL locks the merchant row until the transaction commits, so two concurrent payout requests for the same merchant serialize before reading balance and writing the payout hold.

## 3. The Idempotency

`IdempotencyRecord` has a unique constraint on `(merchant, key)`. During payout creation we lock the merchant row, then read the matching idempotency row with `select_for_update()`. If the first request completed, the stored response body/status is replayed. If it is still in progress, the API returns 409 instead of creating a duplicate payout.

## 4. The State Machine

Illegal transitions are blocked in `Payout.clean_transition`:

```python
if new_status not in self.ALLOWED_TRANSITIONS[self.status]:
    raise ValidationError(...)
```

`FAILED` and `COMPLETED` have no allowed outgoing transitions, so failed-to-completed and completed-to-pending are rejected.

## 5. The AI Audit

One tempting but wrong implementation is:

```python
balance = get_balance(merchant)
if balance >= amount:
    Payout.objects.create(...)
```

That is race-prone because two requests can read the same balance before either deducts. I replaced it with a transaction that locks the merchant row using `select_for_update()` before calculating balance and inserting the payout hold.
