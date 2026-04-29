from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand

from payouts.models import BankAccount, LedgerEntry, Merchant


class Command(BaseCommand):
    help = "Seed demo merchants, bank accounts, and customer payment credits."

    def handle(self, *args, **options):
        User = get_user_model()

        demo_rows = [
            ("merchant1", "Rahul Design Studio", "merchant1@example.com", "HDFC Bank", "4242", 850000),
            ("merchant2", "Pixel Sprint Agency", "merchant2@example.com", "ICICI Bank", "1111", 1250000),
            ("merchant3", "Aarav Freelance", "merchant3@example.com", "Axis Bank", "9876", 420000),
        ]

        for username, name, email, bank_name, last4, opening_credit in demo_rows:
            user, _ = User.objects.get_or_create(username=username, defaults={"email": email})
            user.email = email
            user.set_password("password123")
            user.save()

            merchant, _ = Merchant.objects.get_or_create(
                email=email,
                defaults={"name": name, "user": user},
            )
            merchant.name = name
            merchant.user = user
            merchant.save()

            BankAccount.objects.get_or_create(
                merchant=merchant,
                account_last4=last4,
                defaults={
                    "bank_name": bank_name,
                    "account_holder_name": name,
                    "ifsc": "HDFC0001234",
                    "status": BankAccount.Status.ACTIVE,
                },
            )

            if not merchant.ledger_entries.exists():
                LedgerEntry.objects.create(
                    merchant=merchant,
                    entry_type=LedgerEntry.EntryType.CUSTOMER_PAYMENT,
                    amount_paise=opening_credit,
                    description="Seed customer payment",
                )
                LedgerEntry.objects.create(
                    merchant=merchant,
                    entry_type=LedgerEntry.EntryType.CUSTOMER_PAYMENT,
                    amount_paise=250000,
                    description="Seed customer payment",
                )

        self.stdout.write(self.style.SUCCESS("Seeded demo merchants. Password: password123"))
