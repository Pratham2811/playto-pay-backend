import random
from datetime import timedelta

from celery import shared_task
from django.db import transaction
from django.utils import timezone

from .models import Payout
from .services import fail_payout_and_release


@shared_task
def process_pending_payouts():
    now = timezone.now()
    candidates = Payout.objects.filter(
        status=Payout.Status.PENDING
    ) | Payout.objects.filter(
        status=Payout.Status.PROCESSING,
        processing_started_at__lt=now - timedelta(seconds=30),
        next_retry_at__lte=now,
    )

    processed = 0
    for payout_id in candidates.values_list("id", flat=True)[:25]:
        with transaction.atomic():
            payout = Payout.objects.select_for_update().get(id=payout_id)
            if payout.status == Payout.Status.COMPLETED or payout.status == Payout.Status.FAILED:
                continue

            if payout.status == Payout.Status.PROCESSING and payout.attempt_count >= 3:
                fail_payout_and_release(payout)
                processed += 1
                continue

            if payout.status == Payout.Status.PENDING:
                payout.mark_status(Payout.Status.PROCESSING)

            payout.attempt_count += 1
            payout.next_retry_at = now + timedelta(seconds=2 ** payout.attempt_count)

            roll = random.random()
            if roll < 0.7:
                payout.mark_status(Payout.Status.COMPLETED)
            elif roll < 0.9:
                fail_payout_and_release(payout)
                processed += 1
                continue

            payout.save()
            processed += 1

    return {"processed": processed}
