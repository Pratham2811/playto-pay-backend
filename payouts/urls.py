from django.urls import path

from .views import balance, bank_accounts, health_check, ledger_entries, me, payouts

urlpatterns = [
    path("health/", health_check, name="health-check"),
    path("me/", me, name="me"),
    path("balance/", balance, name="balance"),
    path("bank-accounts/", bank_accounts, name="bank-accounts"),
    path("ledger/", ledger_entries, name="ledger-entries"),
    path("payouts/", payouts, name="payouts"),
]
