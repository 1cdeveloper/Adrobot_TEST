from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from .models import Stream, StreamOffer


@dataclass(frozen=True)
class RecalcResult:
    total: int
    pinned_total: int
    free_count: int


def recalc_weights(stream: Stream) -> RecalcResult:
    offers = list(StreamOffer.objects.filter(stream=stream))

    active = [o for o in offers if o.status == StreamOffer.Status.ACTIVE]
    removed = [o for o in offers if o.status == StreamOffer.Status.REMOVED]
    for o in removed:
        if o.weight != 0:
            o.weight = 0
            o.save(update_fields=["weight", "updated_at"])

    pinned = [o for o in active if o.pinned]
    free = [o for o in active if not o.pinned]

    pinned_total = sum(max(0, int(o.weight)) for o in pinned)
    if pinned_total > 100:
        for o in pinned:
            o.weight = int(round((o.weight / pinned_total) * 100))
            o.save(update_fields=["weight", "updated_at"])
        pinned_total = sum(o.weight for o in pinned)

    remaining = max(0, 100 - pinned_total)
    if not free:
        return RecalcResult(total=pinned_total, pinned_total=pinned_total, free_count=0)

    base = remaining // len(free)
    rem = remaining - (base * len(free))
    for idx, o in enumerate(sorted(free, key=lambda x: x.offer_id)):
        o.weight = base + (1 if idx < rem else 0)
        o.save(update_fields=["weight", "updated_at"])

    total = sum(o.weight for o in stream.stream_offers.filter(status=StreamOffer.Status.ACTIVE))
    return RecalcResult(total=total, pinned_total=pinned_total, free_count=len(free))


def snapshot_as_published(stream: Stream) -> None:
    for o in stream.stream_offers.all():
        o.published_weight = o.weight
        o.published_status = o.status
        o.published_pinned = o.pinned
        o.save(update_fields=["published_weight", "published_status", "published_pinned", "updated_at"])
    stream.is_published = True
    stream.save(update_fields=["is_published"])


def restore_from_published(stream: Stream) -> None:
    for o in stream.stream_offers.all():
        o.weight = o.published_weight
        o.status = o.published_status
        o.pinned = o.published_pinned
        o.save(update_fields=["weight", "status", "pinned", "updated_at"])
    stream.is_published = True
    stream.save(update_fields=["is_published"])


def mark_draft(stream: Stream) -> None:
    if stream.is_published:
        stream.is_published = False
        stream.save(update_fields=["is_published"])

