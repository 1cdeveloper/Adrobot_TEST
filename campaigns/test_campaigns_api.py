import json

import responses
from django.test import Client, TestCase, override_settings

from campaigns.models import Campaign, Stream, StreamOffer


@override_settings(
    KEITARO_API_URL="https://keitaro.test/admin_api/v1",
    KEITARO_API_KEY="test-key",
    KEITARO_DEFAULT_GROUP_ID=1,
    KEITARO_DEFAULT_SOURCE_ID=1,
    KEITARO_DEFAULT_DOMAIN_ID=1,
    KEITARO_DOMAIN_NAME="in.posdk.xyz",
    KEITARO_GROUP_NAME="FORTESTS",
    KEITARO_TRAFFIC_SOURCE_NAME="FORTESTS",
    KEITARO_GROUP_TYPE="campaigns",
)
class CampaignApiTests(TestCase):
    def setUp(self) -> None:
        self.client = Client()

    @responses.activate
    def test_create_campaign_creates_two_streams_and_persists(self):
        responses.add(
            responses.GET,
            "https://keitaro.test/admin_api/v1/domains",
            json=[{"id": 10, "name": "in.posdk.xyz"}],
            status=200,
        )
        responses.add(
            responses.GET,
            "https://keitaro.test/admin_api/v1/groups",
            match=[responses.matchers.query_param_matcher({"type": "campaigns"})],
            json=[{"id": "1", "name": "FORTESTS"}],
            status=200,
        )
        responses.add(
            responses.GET,
            "https://keitaro.test/admin_api/v1/traffic_sources",
            json=[{"id": 20, "name": "FORTESTS"}],
            status=200,
        )
        responses.add(
            responses.POST,
            "https://keitaro.test/admin_api/v1/campaigns",
            json={"id": 999},
            status=201,
        )
        responses.add(
            responses.POST,
            "https://keitaro.test/admin_api/v1/streams",
            json={"id": 111},
            status=201,
        )
        responses.add(
            responses.POST,
            "https://keitaro.test/admin_api/v1/streams",
            json={"id": 222, "offers": [{"offer_id": 123, "share": 50}, {"offer_id": 124, "share": 50}]},
            status=201,
        )

        resp = self.client.post(
            "/campaigns/create/",
            data=json.dumps({"name": "Test", "country_code": "US", "offer_ids": "123,124"}),
            content_type="application/json",
            HTTP_ACCEPT="application/json",
        )
        assert resp.status_code == 200
        assert resp.json() == {"campaign_id": 999}

        c = Campaign.objects.get(keitaro_id=999)
        assert c.country_code == "US"
        assert Stream.objects.filter(campaign=c).count() == 2
        assert Stream.objects.filter(campaign=c, is_google_redirect=True, country_code="US").exists()
        offer_stream = Stream.objects.get(campaign=c, is_google_redirect=False)
        assert offer_stream.keitaro_id == 222
        assert StreamOffer.objects.filter(stream=offer_stream, offer_id=123, weight=50, status="active").exists()
        assert StreamOffer.objects.filter(stream=offer_stream, offer_id=124, weight=50, status="active").exists()

    @responses.activate
    def test_edit_add_offer_creates_stream(self):
        c = Campaign.objects.create(keitaro_id=999, name="Test", country_code="US")
        s = Stream.objects.create(campaign=c, keitaro_id=444, is_published=True, keitaro_payload={"schema": "landings"})
        StreamOffer.objects.create(
            stream=s,
            offer_id=123,
            status="active",
            pinned=False,
            weight=100,
            published_status="active",
            published_weight=100,
            published_pinned=False,
        )

        responses.add(
            responses.GET,
            "https://keitaro.test/admin_api/v1/offers/456",
            json={"id": 456, "name": "Offer"},
            status=200,
        )

        resp = self.client.post(
            "/campaigns/999/edit/",
            data=json.dumps({"action": "add", "offer_id": 456}),
            content_type="application/json",
            HTTP_ACCEPT="application/json",
        )
        assert resp.status_code == 200
        assert resp.json() == {"ok": True}
        assert StreamOffer.objects.filter(stream=s, offer_id=456, status="active").exists()

    @responses.activate
    def test_edit_remove_offer_deletes_stream(self):
        c = Campaign.objects.create(keitaro_id=999, name="Test", country_code="US")
        s = Stream.objects.create(campaign=c, keitaro_id=444, is_published=True, keitaro_payload={"schema": "landings"})
        StreamOffer.objects.create(
            stream=s,
            offer_id=456,
            status="active",
            pinned=False,
            weight=100,
            published_status="active",
            published_weight=100,
            published_pinned=False,
        )

        resp = self.client.post(
            "/campaigns/999/edit/",
            data=json.dumps({"action": "remove", "offer_id": 456}),
            content_type="application/json",
            HTTP_ACCEPT="application/json",
        )
        assert resp.status_code == 200
        assert resp.json() == {"ok": True}
        so = StreamOffer.objects.get(stream=s, offer_id=456)
        assert so.status == "removed"
        assert so.weight == 0

    @responses.activate
    def test_offers_autocomplete(self):
        responses.add(
            responses.GET,
            "https://keitaro.test/admin_api/v1/offers",
            json=[
                {"id": 1, "name": "My Offer"},
                {"id": 2, "name": "Another"},
            ],
            status=200,
        )
        resp = self.client.get("/campaigns/offers?q=off", HTTP_ACCEPT="application/json")
        assert resp.status_code == 200
        data = resp.json()
        assert "results" in data
        assert any(r["id"] == 1 for r in data["results"])

    def test_recalc_with_pinned(self):
        from campaigns.editor import recalc_weights

        c = Campaign.objects.create(keitaro_id=999, name="Test", country_code="US")
        s = Stream.objects.create(campaign=c, keitaro_id=444, is_published=True)
        StreamOffer.objects.create(stream=s, offer_id=1, status="active", pinned=True, weight=25)
        StreamOffer.objects.create(stream=s, offer_id=2, status="active", pinned=False, weight=0)
        StreamOffer.objects.create(stream=s, offer_id=3, status="active", pinned=False, weight=0)
        recalc_weights(s)
        o2 = StreamOffer.objects.get(stream=s, offer_id=2)
        o3 = StreamOffer.objects.get(stream=s, offer_id=3)
        assert o2.weight + o3.weight == 75

