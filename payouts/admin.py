from django.contrib import admin

from .models import BankAccount, IdempotencyRecord, LedgerEntry, Merchant, Payout


@admin.register(Merchant)
class MerchantAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "name", "email", "created_at")
    search_fields = ("name", "email", "user__username")


@admin.register(BankAccount)
class BankAccountAdmin(admin.ModelAdmin):
    list_display = ("id", "merchant", "bank_name", "account_last4", "ifsc", "status")
    list_filter = ("status", "bank_name")
    search_fields = ("merchant__name", "bank_name", "account_last4", "ifsc")


@admin.register(Payout)
class PayoutAdmin(admin.ModelAdmin):
    list_display = ("id", "merchant", "amount_paise", "status", "attempt_count", "created_at")
    list_filter = ("status",)
    search_fields = ("id", "merchant__name")


@admin.register(LedgerEntry)
class LedgerEntryAdmin(admin.ModelAdmin):
    list_display = ("id", "merchant", "entry_type", "amount_paise", "payout", "created_at")
    list_filter = ("entry_type",)
    search_fields = ("merchant__name", "description")


@admin.register(IdempotencyRecord)
class IdempotencyRecordAdmin(admin.ModelAdmin):
    list_display = ("id", "merchant", "key", "status", "response_status_code", "expires_at")
    list_filter = ("status",)
    search_fields = ("merchant__name", "key")
