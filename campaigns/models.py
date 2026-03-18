from django.db import models


class Campaign(models.Model):
    keitaro_id = models.PositiveIntegerField(unique=True)
    name = models.CharField(max_length=255)
    country_code = models.CharField(max_length=2)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return f"{self.name} (Keitaro #{self.keitaro_id})"


class Stream(models.Model):
    campaign = models.ForeignKey(Campaign, on_delete=models.CASCADE, related_name="streams")
    keitaro_id = models.PositiveIntegerField(unique=True)

    # business mapping: google stream vs offer redirect stream
    is_google_redirect = models.BooleanField(default=False)
    country_code = models.CharField(max_length=2, blank=True)
    offer_id = models.PositiveIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    # Editor state
    is_published = models.BooleanField(default=True)  # Published=true, Draft=false
    last_fetched_at = models.DateTimeField(null=True, blank=True)
    # Store original Keitaro stream payload to preserve non-offer fields on push
    keitaro_payload = models.JSONField(default=dict, blank=True)

    def __str__(self) -> str:
        if self.is_google_redirect:
            return f"Stream #{self.keitaro_id}: country={self.country_code} -> google"
        return f"Stream #{self.keitaro_id}: offer_id={self.offer_id}"


class StreamOffer(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        REMOVED = "removed", "Removed"

    stream = models.ForeignKey(Stream, on_delete=models.CASCADE, related_name="stream_offers")
    offer_id = models.PositiveIntegerField()
    weight = models.PositiveIntegerField(default=0)  # percentage share
    pinned = models.BooleanField(default=False)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.ACTIVE)

    # Snapshot of last published/fetched state for Cancel
    published_weight = models.PositiveIntegerField(default=0)
    published_status = models.CharField(max_length=16, choices=Status.choices, default=Status.ACTIVE)
    published_pinned = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ("stream", "offer_id")

    def __str__(self) -> str:
        return f"Offer {self.offer_id} in stream {self.stream.keitaro_id}"
