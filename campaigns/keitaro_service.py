from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from typing import Any

from django.conf import settings
from uuid import uuid4

from keitaro_client import KeitaroClient
from keitaro_client.client import KeitaroClientConfig

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class KeitaroDefaults:
    group_id: int
    source_id: int
    domain_id: int


def get_keitaro_client() -> KeitaroClient:
    return KeitaroClient(
        KeitaroClientConfig(
            api_url=settings.KEITARO_API_URL,
            api_key=settings.KEITARO_API_KEY,
        )
    )


def get_defaults() -> KeitaroDefaults:
    return KeitaroDefaults(
        group_id=settings.KEITARO_DEFAULT_GROUP_ID,
        source_id=settings.KEITARO_DEFAULT_SOURCE_ID,
        domain_id=settings.KEITARO_DEFAULT_DOMAIN_ID,
    )


def build_campaign_payload(name: str, defaults: KeitaroDefaults) -> dict[str, Any]:
    base_alias = "".join(ch.lower() if ch.isalnum() else "-" for ch in name).strip("-") or "campaign"
    suffix = uuid4().hex[:8]
    alias = f"{base_alias[:50]}-{suffix}"

    payload: dict[str, Any] = {
        "name": name,
        "alias": alias[:64],
        "type": getattr(settings, "KEITARO_CAMPAIGN_TYPE", "position"),
    }

    extra_raw = getattr(settings, "KEITARO_CAMPAIGN_EXTRA_JSON", "") or ""
    if extra_raw:
        try:
            extra = json.loads(extra_raw)
            if isinstance(extra, dict):
                payload.update(extra)
        except ValueError:
            logger.warning("Некорректный KEITARO_CAMPAIGN_EXTRA_JSON, игнорирую")

    return payload


def resolve_keitaro_ids_by_name(client: KeitaroClient) -> dict[str, Any]:
    extra: dict[str, Any] = {}

    domain_name = getattr(settings, "KEITARO_DOMAIN_NAME", "") or ""
    group_name = getattr(settings, "KEITARO_GROUP_NAME", "") or ""
    ts_name = getattr(settings, "KEITARO_TRAFFIC_SOURCE_NAME", "") or ""

    if domain_name:
        domains = client.list_domains()
        match = next((d for d in domains if str(d.get("name", "")).strip() == domain_name), None)
        if match and match.get("id") is not None:
            extra["domain_id"] = int(match["id"])
        else:
            logger.warning("Домен Keitaro не найден по имени: %s", domain_name)

    if group_name:
        group_type = getattr(settings, "KEITARO_GROUP_TYPE", "") or ""
        groups = client.list_groups(group_type=group_type or None)
        match = next((g for g in groups if str(g.get("name", "")).strip() == group_name), None)
        if match and match.get("id") is not None:
            extra["group_id"] = match["id"]
        else:
            logger.warning("Группа Keitaro не найдена по имени: %s", group_name)

    if ts_name:
        sources = client.list_traffic_sources()
        match = next((s for s in sources if str(s.get("name", "")).strip() == ts_name), None)
        if match and match.get("id") is not None:
            extra["traffic_source_id"] = int(match["id"])
        else:
            logger.warning("Источник трафика Keitaro не найден по имени: %s", ts_name)

    return extra


def build_country_google_stream(country_code: str, *, redirect_url: str = "https://google.com") -> dict[str, Any]:
    raw = getattr(settings, "KEITARO_STREAM_GOOGLE_JSON", "") or ""
    if raw:
        try:
            rendered = raw.format(country_code=country_code)
            payload = json.loads(rendered)
            if isinstance(payload, dict):
                return payload
        except Exception:  # noqa: BLE001
            logger.warning("Некорректный KEITARO_STREAM_GOOGLE_JSON, использую значение по умолчанию")

    return {
        "name": f"Поток: {country_code} → redirect",
        "type": "regular",
        "state": "active",
        "schema": "redirect",
        "filters": [{"name": "country", "mode": "accept", "payload": [country_code]}],
        "action_type": getattr(settings, "KEITARO_STREAM_GOOGLE_ACTION_TYPE", "http"),
        "action_payload": redirect_url,
        "action_options": None,
        "offers": [],
        "landings": [],
    }


def build_offer_fallback_stream(offer_ids: list[int] | int, *, name: str | None = None) -> dict[str, Any]:
    raw = getattr(settings, "KEITARO_STREAM_OFFER_JSON", "") or ""
    if raw:
        try:
            first = offer_ids[0] if isinstance(offer_ids, list) else int(offer_ids)
            rendered = raw.format(offer_id=first, name=(name or f"Оффер {first}"))
            payload = json.loads(rendered)
            if isinstance(payload, dict):
                return payload
        except Exception:  # noqa: BLE001
            logger.warning("Некорректный KEITARO_STREAM_OFFER_JSON, использую значение по умолчанию")

    schema = getattr(settings, "KEITARO_STREAM_OFFER_SCHEMA", "landings")
    action_type = getattr(settings, "KEITARO_STREAM_OFFER_ACTION_TYPE", "http")
    if action_type == "ht":
        action_type = "http"

    if isinstance(offer_ids, list):
        ids = [int(x) for x in offer_ids]
    else:
        ids = [int(offer_ids)]

    payload_template = getattr(settings, "KEITARO_STREAM_OFFER_ACTION_PAYLOAD_TEMPLATE", "") or ""
    action_payload = payload_template.format(offer_id=int(ids[0])) if payload_template else None

    active = [{"offer_id": oid, "share": 0, "state": "active"} for oid in ids]
    base = 100 // len(active)
    rem = 100 - base * len(active)
    for idx, o in enumerate(sorted(active, key=lambda x: x["offer_id"])):
        o["share"] = base + (1 if idx < rem else 0)

    stream: dict[str, Any] = {
        "name": name or "Поток с офферами",
        "type": "regular",
        "state": "active",
        "schema": schema,
        "filters": [],
        "action_type": action_type,
        "action_payload": action_payload,
        "action_options": None,
        "offers": active,
        "landings": [],
    }

    return stream

