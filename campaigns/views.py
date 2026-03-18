from __future__ import annotations

import json
import logging
from typing import Any

from django.http import HttpRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods
from django.utils import timezone

from keitaro_client import KeitaroAPIError

from .forms import CampaignCreateForm, CampaignEditForm
from .editor import mark_draft, recalc_weights, restore_from_published, snapshot_as_published
from .keitaro_service import (
    build_campaign_payload,
    build_country_google_stream,
    build_offer_fallback_stream,
    get_defaults,
    get_keitaro_client,
    resolve_keitaro_ids_by_name,
)
from .models import Campaign, Stream, StreamOffer

logger = logging.getLogger(__name__)


def _wants_json(request: HttpRequest) -> bool:
    accept = request.headers.get("Accept", "")
    return request.content_type == "application/json" or "application/json" in accept


def _parse_body(request: HttpRequest) -> dict[str, Any]:
    if request.content_type == "application/json":
        try:
            return json.loads(request.body.decode("utf-8") or "{}")
        except ValueError:
            return {}
    return request.POST.dict()


def _error_json(message: str, *, status: int = 400, details: object | None = None) -> JsonResponse:
    payload: dict[str, Any] = {"error": message}
    if details is not None:
        payload["details"] = details
    return JsonResponse(payload, status=status)


@require_http_methods(["GET"])
def campaign_index(request: HttpRequest):
    campaigns = Campaign.objects.order_by("-created_at")
    return render(request, "campaigns/index.html", {"campaigns": campaigns})


@require_http_methods(["POST"])
def campaign_import(request: HttpRequest):
    raw = (request.POST.get("campaign_id") or "").strip()
    if not raw.isdigit():
        return _error_json("Некорректный campaign_id", status=400) if _wants_json(request) else redirect("campaign_index")
    cid = int(raw)

    client = get_keitaro_client()
    try:
        kt_campaign = client.get_campaign(cid)
    except KeitaroAPIError as e:
        return _error_json(str(e), status=e.status_code or 502, details=e.payload)

    name = kt_campaign.get("name") or f"Кампания {cid}"
    country = "США"
    campaign, _ = Campaign.objects.update_or_create(
        keitaro_id=cid,
        defaults={"name": str(name), "country_code": country},
    )

    try:
        kt_streams = client.list_streams(campaign_id=cid)
    except KeitaroAPIError:
        return redirect("campaign_detail", keitaro_id=cid)

    now = timezone.now()
    for s in kt_streams:
        sid = s.get("id") or s.get("stream_id")
        if sid is None:
            continue
        sid = int(sid)
        stream_obj, _ = Stream.objects.update_or_create(
            keitaro_id=sid,
            defaults={
                "campaign": campaign,
                "is_google_redirect": False,
                "country_code": "",
                "offer_id": None,
                "keitaro_payload": s,
                "last_fetched_at": now,
                "is_published": True,
            },
        )
        offers = s.get("offers") or []
        kt_offer_ids = set()
        for o in offers:
            oid = o.get("offer_id") or o.get("id")
            if oid is None:
                continue
            oid = int(oid)
            kt_offer_ids.add(oid)
            weight = int(o.get("share") or o.get("weight") or 0)
            StreamOffer.objects.update_or_create(
                stream=stream_obj,
                offer_id=oid,
                defaults={
                    "status": StreamOffer.Status.ACTIVE,
                    "weight": weight,
                    "pinned": False,
                    "published_status": StreamOffer.Status.ACTIVE,
                    "published_weight": weight,
                    "published_pinned": False,
                },
            )
        for so in stream_obj.stream_offers.exclude(offer_id__in=kt_offer_ids):
            so.status = StreamOffer.Status.REMOVED
            so.weight = 0
            so.pinned = False
            so.published_status = StreamOffer.Status.REMOVED
            so.published_weight = 0
            so.published_pinned = False
            so.save()

    return redirect("campaign_detail", keitaro_id=cid)


@require_http_methods(["GET", "POST"])
def campaign_create(request: HttpRequest):
    if request.method == "GET":
        return render(request, "campaigns/create.html", {"form": CampaignCreateForm()})

    data = _parse_body(request)
    form = CampaignCreateForm(data)
    if not form.is_valid():
        return _error_json("Ошибка валидации", status=400, details=form.errors) if _wants_json(request) else render(
            request, "campaigns/create.html", {"form": form}, status=400
        )

    defaults = get_defaults()
    client = get_keitaro_client()
    try:
        camp_payload = build_campaign_payload(form.cleaned_data["name"], defaults)
        camp_payload.update(resolve_keitaro_ids_by_name(client))
        logger.info("Создание кампании в Keitaro: payload=%s", camp_payload)
        created_campaign = client.create_campaign(camp_payload)
        campaign_id = int(created_campaign.get("id") or created_campaign.get("campaign_id") or 0)
        if not campaign_id:
            return _error_json("Keitaro вернул неожиданный ответ по кампании", status=502, details=created_campaign)

        redirect_url = (form.cleaned_data.get("redirect_url") or "https://google.com").strip()
        s1_payload = build_country_google_stream(form.cleaned_data["country_code"].upper(), redirect_url=redirect_url)
        logger.info("Создание потока redirect в Keitaro: payload=%s", s1_payload)
        s1 = client.create_stream(campaign_id, s1_payload)
        s1_id = int(s1.get("id") or s1.get("stream_id") or 0)
        if not s1_id:
            return _error_json("Keitaro вернул неожиданный ответ по redirect-потоку", status=502, details=s1)

        offer_ids = list(form.cleaned_data["offer_ids_list"])
        s2_payload = build_offer_fallback_stream(offer_ids)
        logger.info("Создание потока с офферами в Keitaro: payload=%s", s2_payload)
        s2 = client.create_stream(campaign_id, s2_payload)
        s2_id = int(s2.get("id") or s2.get("stream_id") or 0)
        if not s2_id:
            return _error_json("Keitaro вернул неожиданный ответ по потоку с офферами", status=502, details=s2)

    except KeitaroAPIError as e:
        return _error_json(str(e), status=e.status_code or 502, details=e.payload)
    except Exception as e:  # noqa: BLE001
        logger.exception("Неожиданная ошибка при создании кампании")
        return _error_json("Неожиданная ошибка", status=500, details=str(e))

    campaign, _ = Campaign.objects.update_or_create(
        keitaro_id=campaign_id,
        defaults={
            "name": form.cleaned_data["name"],
            "country_code": form.cleaned_data["country_code"].upper(),
        },
    )
    Stream.objects.update_or_create(
        keitaro_id=s1_id,
        defaults={
            "campaign": campaign,
            "is_google_redirect": True,
            "country_code": form.cleaned_data["country_code"].upper(),
            "offer_id": None,
        },
    )
    offer_stream, _ = Stream.objects.update_or_create(
        keitaro_id=s2_id,
        defaults={
            "campaign": campaign,
            "is_google_redirect": False,
            "country_code": "",
            "offer_id": offer_ids[0] if offer_ids else None,
            "keitaro_payload": s2 if isinstance(s2, dict) else {},
            "last_fetched_at": timezone.now(),
            "is_published": True,
        },
    )

    kt_offers = (s2.get("offers") if isinstance(s2, dict) else None) or []
    shares_by_id = {}
    for o in kt_offers:
        oid = o.get("offer_id") or o.get("id")
        if oid is None:
            continue
        shares_by_id[int(oid)] = int(o.get("share") or o.get("weight") or 0)

    if shares_by_id:
        for oid in offer_ids:
            w = int(shares_by_id.get(int(oid), 0))
            StreamOffer.objects.update_or_create(
                stream=offer_stream,
                offer_id=int(oid),
                defaults={
                    "status": StreamOffer.Status.ACTIVE,
                    "weight": w,
                    "pinned": False,
                    "published_status": StreamOffer.Status.ACTIVE,
                    "published_weight": w,
                    "published_pinned": False,
                },
            )
    else:
        base = 100 // len(offer_ids)
        rem = 100 - base * len(offer_ids)
        for idx, oid in enumerate(sorted(offer_ids)):
            w = base + (1 if idx < rem else 0)
            StreamOffer.objects.update_or_create(
                stream=offer_stream,
                offer_id=int(oid),
                defaults={
                    "status": StreamOffer.Status.ACTIVE,
                    "weight": w,
                    "pinned": False,
                    "published_status": StreamOffer.Status.ACTIVE,
                    "published_weight": w,
                    "published_pinned": False,
                },
            )

    if _wants_json(request):
        return JsonResponse({"campaign_id": campaign_id})
    return redirect("campaign_detail", keitaro_id=campaign_id)


@require_http_methods(["GET"])
def offers_autocomplete(request: HttpRequest):
    q = (request.GET.get("q") or "").strip().lower()
    if len(q) < 1:
        return JsonResponse({"results": []})

    client = get_keitaro_client()
    try:
        offers = client.list_offers()
    except KeitaroAPIError as e:
        return _error_json(str(e), status=e.status_code or 502, details=e.payload)

    results = []
    for o in offers:
        oid = o.get("id") or o.get("offer_id")
        name = o.get("name") or o.get("title") or ""
        if oid is None:
            continue
        if q in str(name).lower() or q in str(oid):
            results.append({"id": int(oid), "name": str(name)})
        if len(results) >= 10:
            break

    return JsonResponse({"results": results})


@require_http_methods(["GET"])
def campaign_detail(request: HttpRequest, keitaro_id: int):
    campaign = get_object_or_404(Campaign, keitaro_id=keitaro_id)
    streams = campaign.streams.order_by("created_at").prefetch_related("stream_offers")
    return render(
        request,
        "campaigns/detail.html",
        {
            "campaign": campaign,
            "streams": streams,
        },
    )


@require_http_methods(["POST"])
def editor_fetch_streams(request: HttpRequest, keitaro_id: int):
    campaign = get_object_or_404(Campaign, keitaro_id=keitaro_id)
    client = get_keitaro_client()
    try:
        kt_streams = client.list_streams(campaign_id=campaign.keitaro_id)
    except KeitaroAPIError as e:
        return _error_json(str(e), status=e.status_code or 502, details=e.payload)

    # Sync only streams that carry offers[]; ignore other stream content
    now = timezone.now()
    seen_stream_ids: set[int] = set()

    for s in kt_streams:
        sid = s.get("id") or s.get("stream_id")
        if sid is None:
            continue
        sid = int(sid)
        seen_stream_ids.add(sid)

        offers = s.get("offers") or []
        stream_obj, _ = Stream.objects.update_or_create(
            keitaro_id=sid,
            defaults={
                "campaign": campaign,
                "is_google_redirect": False,
                "country_code": "",
                "offer_id": None,
                "keitaro_payload": s,
                "last_fetched_at": now,
                "is_published": True,
            },
        )

        # Streams without offers: keep them as empty streams in UI
        kt_offer_ids = set()
        for o in offers:
            oid = o.get("offer_id") or o.get("id")
            if oid is None:
                continue
            oid = int(oid)
            kt_offer_ids.add(oid)
            weight = int(o.get("share") or o.get("weight") or 0)
            so, _ = StreamOffer.objects.update_or_create(
                stream=stream_obj,
                offer_id=oid,
                defaults={
                    "status": StreamOffer.Status.ACTIVE,
                    "weight": weight,
                    "pinned": False,
                    "published_status": StreamOffer.Status.ACTIVE,
                    "published_weight": weight,
                    "published_pinned": False,
                },
            )
            # If it existed and was previously removed locally, restore to active since it's present in Keitaro.
            if so.status != StreamOffer.Status.ACTIVE:
                so.status = StreamOffer.Status.ACTIVE
                so.weight = weight
                so.pinned = False
                so.published_status = StreamOffer.Status.ACTIVE
                so.published_weight = weight
                so.published_pinned = False
                so.save()

        # If we know offers locally but they disappeared from Keitaro: mark as Removed (grey), keep record
        for so in stream_obj.stream_offers.exclude(offer_id__in=kt_offer_ids):
            so.status = StreamOffer.Status.REMOVED
            so.weight = 0
            so.pinned = False
            so.published_status = StreamOffer.Status.REMOVED
            so.published_weight = 0
            so.published_pinned = False
            so.save()

    # Optionally: keep existing local streams even if not returned by API.
    return redirect("campaign_detail", keitaro_id=campaign.keitaro_id)


@require_http_methods(["POST"])
def campaign_edit(request: HttpRequest, keitaro_id: int):
    campaign = get_object_or_404(Campaign, keitaro_id=keitaro_id)
    data = _parse_body(request)
    form = CampaignEditForm(data)
    if not form.is_valid():
        return _error_json("Validation error", status=400, details=form.errors) if _wants_json(request) else redirect(
            "campaign_detail", keitaro_id=keitaro_id
        )

    action = form.cleaned_data["action"]
    offer_id = int(form.cleaned_data["offer_id"])

    # Legacy endpoint: modify offers inside existing offer-stream (do NOT create/delete streams).
    # We pick the first stream that has offers (or schema=landings in payload).
    stream = (
        Stream.objects.filter(campaign=campaign)
        .prefetch_related("stream_offers")
        .order_by("-created_at")
        .filter(stream_offers__isnull=False)
        .first()
    )
    if not stream:
        stream = Stream.objects.filter(campaign=campaign, keitaro_payload__schema="landings").order_by("-created_at").first()
    if not stream:
        return _error_json("Поток с офферами не найден. Нажмите Fetch Streams.", status=404)

    client = get_keitaro_client()
    try:
        if action == "add":
            client.get_offer(offer_id)
            so, created = StreamOffer.objects.get_or_create(stream=stream, offer_id=offer_id)
            so.status = StreamOffer.Status.ACTIVE
            if created:
                so.weight = 0
                so.pinned = False
                so.published_status = StreamOffer.Status.REMOVED
                so.published_weight = 0
                so.published_pinned = False
            so.save()
            mark_draft(stream)
            recalc_weights(stream)
        elif action == "remove":
            so = StreamOffer.objects.filter(stream=stream, offer_id=offer_id).first()
            if not so:
                return _error_json("Оффер не найден в потоке", status=404)
            so.status = StreamOffer.Status.REMOVED
            so.weight = 0
            so.pinned = False
            so.save(update_fields=["status", "weight", "pinned", "updated_at"])
            mark_draft(stream)
            recalc_weights(stream)
        else:
            return _error_json("Некорректное действие", status=400)
    except KeitaroAPIError as e:
        return _error_json(str(e), status=e.status_code or 502, details=e.payload)
    except Exception as e:  # noqa: BLE001
        logger.exception("Неожиданная ошибка при редактировании кампании")
        return _error_json("Неожиданная ошибка", status=500, details=str(e))

    if _wants_json(request):
        return JsonResponse({"ok": True})
    return redirect("campaign_detail", keitaro_id=keitaro_id)


@require_http_methods(["POST"])
def editor_add_offer(request: HttpRequest, keitaro_id: int, stream_id: int):
    campaign = get_object_or_404(Campaign, keitaro_id=keitaro_id)
    stream = get_object_or_404(Stream, campaign=campaign, keitaro_id=stream_id)
    offer_id_raw = (request.POST.get("offer_id") or "").strip()
    if not offer_id_raw.isdigit():
        return _error_json("Некорректный offer_id", status=400) if _wants_json(request) else redirect(
            "campaign_detail", keitaro_id=keitaro_id
        )
    offer_id = int(offer_id_raw)

    client = get_keitaro_client()
    try:
        client.get_offer(offer_id)
    except KeitaroAPIError as e:
        return _error_json(str(e), status=e.status_code or 502, details=e.payload)

    so, created = StreamOffer.objects.get_or_create(stream=stream, offer_id=offer_id)
    so.status = StreamOffer.Status.ACTIVE
    if created:
        so.weight = 0
        so.pinned = False
        so.published_status = StreamOffer.Status.REMOVED
        so.published_weight = 0
        so.published_pinned = False
    so.save()

    mark_draft(stream)
    recalc_weights(stream)
    return redirect("campaign_detail", keitaro_id=keitaro_id)


@require_http_methods(["POST"])
def editor_remove_offer(request: HttpRequest, keitaro_id: int, stream_id: int, offer_id: int):
    campaign = get_object_or_404(Campaign, keitaro_id=keitaro_id)
    stream = get_object_or_404(Stream, campaign=campaign, keitaro_id=stream_id)
    so = get_object_or_404(StreamOffer, stream=stream, offer_id=offer_id)
    so.status = StreamOffer.Status.REMOVED
    so.pinned = False
    so.weight = 0
    so.save()
    mark_draft(stream)
    recalc_weights(stream)
    return redirect("campaign_detail", keitaro_id=keitaro_id)


@require_http_methods(["POST"])
def editor_bring_back_offer(request: HttpRequest, keitaro_id: int, stream_id: int, offer_id: int):
    campaign = get_object_or_404(Campaign, keitaro_id=keitaro_id)
    stream = get_object_or_404(Stream, campaign=campaign, keitaro_id=stream_id)
    so = get_object_or_404(StreamOffer, stream=stream, offer_id=offer_id)
    so.status = StreamOffer.Status.ACTIVE
    so.save()
    mark_draft(stream)
    recalc_weights(stream)
    return redirect("campaign_detail", keitaro_id=keitaro_id)


@require_http_methods(["POST"])
def editor_toggle_pin(request: HttpRequest, keitaro_id: int, stream_id: int, offer_id: int):
    campaign = get_object_or_404(Campaign, keitaro_id=keitaro_id)
    stream = get_object_or_404(Stream, campaign=campaign, keitaro_id=stream_id)
    so = get_object_or_404(StreamOffer, stream=stream, offer_id=offer_id)
    if so.status == StreamOffer.Status.REMOVED:
        return redirect("campaign_detail", keitaro_id=keitaro_id)
    so.pinned = not so.pinned
    so.save()
    mark_draft(stream)
    recalc_weights(stream)
    return redirect("campaign_detail", keitaro_id=keitaro_id)


@require_http_methods(["POST"])
def editor_set_weight(request: HttpRequest, keitaro_id: int, stream_id: int, offer_id: int):
    campaign = get_object_or_404(Campaign, keitaro_id=keitaro_id)
    stream = get_object_or_404(Stream, campaign=campaign, keitaro_id=stream_id)
    so = get_object_or_404(StreamOffer, stream=stream, offer_id=offer_id)
    if so.status == StreamOffer.Status.REMOVED:
        return redirect("campaign_detail", keitaro_id=keitaro_id)
    w_raw = (request.POST.get("weight") or "").strip()
    if not w_raw.isdigit():
        return redirect("campaign_detail", keitaro_id=keitaro_id)
    w = max(0, min(100, int(w_raw)))
    so.weight = w
    so.pinned = True
    so.save()
    mark_draft(stream)
    recalc_weights(stream)
    return redirect("campaign_detail", keitaro_id=keitaro_id)


@require_http_methods(["POST"])
def editor_cancel_stream(request: HttpRequest, keitaro_id: int, stream_id: int):
    campaign = get_object_or_404(Campaign, keitaro_id=keitaro_id)
    stream = get_object_or_404(Stream, campaign=campaign, keitaro_id=stream_id)
    restore_from_published(stream)
    recalc_weights(stream)
    return redirect("campaign_detail", keitaro_id=keitaro_id)


@require_http_methods(["POST"])
def editor_push_stream(request: HttpRequest, keitaro_id: int, stream_id: int):
    campaign = get_object_or_404(Campaign, keitaro_id=keitaro_id)
    stream = get_object_or_404(Stream, campaign=campaign, keitaro_id=stream_id)
    if stream.is_published:
        return redirect("campaign_detail", keitaro_id=keitaro_id)

    offers_payload = []
    for o in stream.stream_offers.filter(status=StreamOffer.Status.ACTIVE).order_by("offer_id"):
        offers_payload.append({"offer_id": o.offer_id, "share": o.weight, "state": "active"})

    base = dict(stream.keitaro_payload or {})
    base.pop("id", None)
    base.pop("uid", None)
    base.pop("updated_at", None)
    base.pop("created_at", None)
    base["offers"] = offers_payload

    client = get_keitaro_client()
    try:
        logger.info("Публикация потока в Keitaro: payload=%s", base)
        updated = client.update_stream(stream.keitaro_id, base)
    except KeitaroAPIError as e:
        return _error_json(str(e), status=e.status_code or 502, details=e.payload)

    # Persist updated payload and snapshot as published
    stream.keitaro_payload = updated if isinstance(updated, dict) else (stream.keitaro_payload or {})
    stream.is_published = True
    stream.save(update_fields=["keitaro_payload", "is_published"])
    snapshot_as_published(stream)
    return redirect("campaign_detail", keitaro_id=keitaro_id)
