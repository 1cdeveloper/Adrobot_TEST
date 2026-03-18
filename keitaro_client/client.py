from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from typing import Any

import requests

from .errors import KeitaroAPIError

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class KeitaroClientConfig:
    api_url: str
    api_key: str
    timeout_seconds: int = 30


class KeitaroClient:
    """Minimal Keitaro Admin API v1 wrapper."""

    def __init__(self, config: KeitaroClientConfig):
        if not config.api_url:
            raise ValueError("KEITARO_API_URL is required")
        if not config.api_key:
            raise ValueError("KEITARO_API_KEY is required")
        self._config = config
        self._session = requests.Session()
        self._session.headers.update(
            {
                "Api-Key": self._config.api_key,
                "Accept": "application/json",
                "Content-Type": "application/json",
            }
        )

    def _url(self, path: str) -> str:
        return f"{self._config.api_url.rstrip('/')}/{path.lstrip('/')}"

    def _request(
        self,
        method: str,
        path: str,
        *,
        json_data: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
    ) -> Any:
        url = self._url(path)
        try:
            resp = self._session.request(
                method,
                url,
                json=json_data,
                params=params,
                timeout=self._config.timeout_seconds,
            )
        except requests.RequestException as e:
            logger.exception("Keitaro request failed: %s %s", method, url)
            raise KeitaroAPIError("Keitaro API request failed", payload=str(e)) from e

        if 200 <= resp.status_code < 300:
            if not resp.content:
                return None
            try:
                return resp.json()
            except ValueError:
                return resp.text

        payload: object
        try:
            payload = resp.json()
        except ValueError:
            payload = resp.text

        logger.error(
            "Keitaro API error %s %s -> %s: %s",
            method,
            url,
            resp.status_code,
            json.dumps(payload, ensure_ascii=False) if not isinstance(payload, str) else payload,
        )
        raise KeitaroAPIError(
            f"Keitaro API error ({resp.status_code})",
            status_code=resp.status_code,
            payload=payload,
        )

    def create_campaign(self, data: dict[str, Any]) -> dict[str, Any]:
        return self._request("POST", "/campaigns", json_data=data)

    def get_campaign(self, campaign_id: int) -> dict[str, Any]:
        return self._request("GET", f"/campaigns/{campaign_id}")

    def list_offers(self) -> list[dict[str, Any]]:
        data = self._request("GET", "/offers")
        return data if isinstance(data, list) else (data.get("data") or data.get("offers") or [])

    def get_offer(self, offer_id: int) -> dict[str, Any]:
        return self._request("GET", f"/offers/{offer_id}")

    def list_domains(self) -> list[dict[str, Any]]:
        data = self._request("GET", "/domains")
        return data if isinstance(data, list) else (data.get("data") or data.get("domains") or [])

    def list_groups(self, *, group_type: str | None = None) -> list[dict[str, Any]]:
        params = {"type": group_type} if group_type else None
        data = self._request("GET", "/groups", params=params)
        return data if isinstance(data, list) else (data.get("data") or data.get("groups") or [])

    def list_traffic_sources(self) -> list[dict[str, Any]]:
        data = self._request("GET", "/traffic_sources")
        return data if isinstance(data, list) else (data.get("data") or data.get("traffic_sources") or [])

    def get_stream(self, stream_id: int) -> dict[str, Any]:
        return self._request("GET", f"/streams/{stream_id}")

    def list_streams(self, *, campaign_id: int) -> list[dict[str, Any]]:
        try:
            data = self._request("GET", f"/campaigns/{campaign_id}/streams")
            return data if isinstance(data, list) else (data.get("data") or data.get("streams") or [])
        except KeitaroAPIError as e:
            if e.status_code not in {404, 405}:
                raise

        try:
            data = self._request("GET", "/streams", params={"campaign_id": campaign_id})
            return data if isinstance(data, list) else (data.get("data") or data.get("streams") or [])
        except KeitaroAPIError as e:
            if e.status_code != 404:
                raise
            campaign = self.get_campaign(campaign_id)
            streams = campaign.get("streams") or []
            if not isinstance(streams, list):
                return []
            enriched: list[dict[str, Any]] = []
            for s in streams:
                sid = s.get("id") or s.get("stream_id")
                if sid is None:
                    continue
                if "offers" in s:
                    enriched.append(s)
                    continue
                try:
                    enriched.append(self.get_stream(int(sid)))
                except KeitaroAPIError:
                    enriched.append(s)
            return enriched

    def update_stream(self, stream_id: int, data: dict[str, Any]) -> dict[str, Any]:
        return self._request("PUT", f"/streams/{stream_id}", json_data=data)

    def create_stream(self, campaign_id: int, data: dict[str, Any]) -> dict[str, Any]:
        payload = {"campaign_id": campaign_id, **data}
        return self._request("POST", "/streams", json_data=payload)

    def delete_stream(self, stream_id: int) -> None:
        self._request("DELETE", f"/streams/{stream_id}")
