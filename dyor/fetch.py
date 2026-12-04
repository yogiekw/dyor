"""Assemble the data pack for one Solana mint address.

Every field in the returned pack comes straight from a CoinGecko /
GeckoTerminal response. Missing data stays None — the scoring layer only
fires on signals the pack actually supports, and the memo prints "n/a"
rather than inventing a number.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

from .client import CoinGeckoClient, CoinGeckoError

NETWORK = "solana"


def _attrs(payload: Optional[dict]) -> dict:
    if not payload:
        return {}
    data = payload.get("data") or {}
    return data.get("attributes") or {}


def _f(value: Any) -> Optional[float]:
    """Best-effort float conversion; CoinGecko often ships numbers as strings."""
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _yn(value: Any) -> Optional[bool]:
    """Normalize the API's yes/no/unknown string fields to True/False/None."""
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        v = value.strip().lower()
        if v == "yes":
            return True
        if v == "no":
            return False
    return None


def fetch_token_pack(client: CoinGeckoClient, mint: str) -> dict:
    """Fetch everything DYOR knows how to use about one mint.

    Returns a plain dict (the "data pack") consumed by scoring + memo.
    Raises CoinGeckoError if the token itself cannot be found at all.
    """
    pack: dict[str, Any] = {
        "mint": mint,
        "network": NETWORK,
        "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "errors": [],
    }

    # 1) Core onchain token data (price, FDV, volume, total liquidity).
    token_payload = client.onchain_token(NETWORK, mint)
    t = _attrs(token_payload)
    if not t:
        raise CoinGeckoError(f"token {mint} not found on {NETWORK}", status=404)
    pack["token"] = {
        "name": t.get("name"),
        "symbol": t.get("symbol"),
        "decimals": t.get("decimals"),
        "image_url": t.get("image_url"),
        "coingecko_coin_id": t.get("coingecko_coin_id"),
        "price_usd": _f(t.get("price_usd")),
        "fdv_usd": _f(t.get("fdv_usd")),
        "market_cap_usd": _f(t.get("market_cap_usd")),
        "total_supply": _f(t.get("total_supply")),
        "circulating_supply": _f(t.get("circulating_supply")),
        "volume_usd_h24": _f((t.get("volume_usd") or {}).get("h24")),
        "volume_usd_h6": _f((t.get("volume_usd") or {}).get("h6")),
        "volume_usd_h1": _f((t.get("volume_usd") or {}).get("h1")),
        "price_change_h24": _f((t.get("price_change_percentage") or {}).get("h24")),
        "price_change_h6": _f((t.get("price_change_percentage") or {}).get("h6")),
        "price_change_h1": _f((t.get("price_change_percentage") or {}).get("h1")),
        "total_reserve_in_usd": _f(t.get("total_reserve_in_usd")),
        "gt_score": _f(t.get("gt_score")),
    }

    # 2) Token info: socials, description, holder distribution, authorities.
    try:
        info = _attrs(client.onchain_token_info(NETWORK, mint))
    except CoinGeckoError as exc:
        info = {}
        pack["errors"].append(f"token info unavailable: {exc}")
    holders = info.get("holders") or {}
    dist = holders.get("distribution_percentage") or {}
    pack["info"] = {
        "description": info.get("description"),
        "websites": info.get("websites") or [],
        "twitter_handle": info.get("twitter_handle"),
        "telegram_handle": info.get("telegram_handle"),
        "discord_url": info.get("discord_url"),
        "gt_score": _f(info.get("gt_score")),
        "holder_count": holders.get("count"),
        "dist_top_10": _f(dist.get("top_10")),
        "dist_top_25": _f(dist.get("top_25")),
        "dist_top_50": _f(dist.get("top_50")),
        "dist_top_100": _f(dist.get("top_100")),
        # Authority fields arrive as "yes"/"no"/"unknown" strings; they are
        # normalized to True/False/None (None = not reported / unknown).
        "mint_authority": _yn(info.get("mint_authority")),
        "freeze_authority": _yn(info.get("freeze_authority")),
        "is_honeypot": _yn(info.get("is_honeypot")),
    }
    if pack["token"]["gt_score"] is None:
        pack["token"]["gt_score"] = pack["info"]["gt_score"]

    # 3) Pools: top pool stats + earliest pool creation (= best age proxy).
    pools: list[dict] = []
    try:
        pools_payload = client.onchain_token_pools(NETWORK, mint)
        for item in pools_payload.get("data") or []:
            a = item.get("attributes") or {}
            tx = (a.get("transactions") or {}).get("h24") or {}
            pools.append(
                {
                    "name": a.get("name"),
                    "address": a.get("address"),
                    "dex": (item.get("relationships") or {})
                    .get("dex", {})
                    .get("data", {})
                    .get("id"),
                    "created_at": a.get("pool_created_at"),
                    "reserve_in_usd": _f(a.get("reserve_in_usd")),
                    "volume_usd_h24": _f((a.get("volume_usd") or {}).get("h24")),
                    "price_change_h24": _f(
                        (a.get("price_change_percentage") or {}).get("h24")
                    ),
                    "buys_h24": tx.get("buys"),
                    "sells_h24": tx.get("sells"),
                    "buyers_h24": tx.get("buyers"),
                    "sellers_h24": tx.get("sellers"),
                }
            )
    except CoinGeckoError as exc:
        pack["errors"].append(f"pools unavailable: {exc}")
    pack["pools"] = pools
    pack["pool_count"] = len(pools)
    created = sorted(p["created_at"] for p in pools if p.get("created_at"))
    pack["earliest_pool_created_at"] = created[0] if created else None
    pack["top_pool"] = max(
        pools, key=lambda p: p["reserve_in_usd"] or 0, default=None
    )

    # Brand-new tokens: the token-level aggregates lag minutes-to-hours
    # behind the pool data. When they are missing, aggregate the same
    # figures from the pools we already fetched (still 100% fetched data)
    # and record the provenance so the memo can disclose it.
    aggregated: list[str] = []
    if pack["token"]["total_reserve_in_usd"] is None:
        reserves = [p["reserve_in_usd"] for p in pools if p["reserve_in_usd"] is not None]
        if reserves:
            pack["token"]["total_reserve_in_usd"] = sum(reserves)
            aggregated.append("total DEX liquidity")
    if pack["token"]["volume_usd_h24"] is None:
        volumes = [p["volume_usd_h24"] for p in pools if p["volume_usd_h24"] is not None]
        if volumes:
            pack["token"]["volume_usd_h24"] = sum(volumes)
            aggregated.append("24h volume")
    pack["pool_aggregated_fields"] = aggregated

    # 4) Top holders list (paid tiers). Optional enrichment: the scoring
    #    layer works off the distribution percentages when this is absent.
    pack["top_holders"] = None
    try:
        holders_payload = client.onchain_top_holders(NETWORK, mint)
        # CoinGecko Pro shape (verified live 4 Dec 2026): data is one
        # object whose attributes hold a flat "holders" list. A list
        # shaped data field (GeckoTerminal style) is handled too.
        data = holders_payload.get("data") or {}
        if isinstance(data, dict):
            holder_items = (data.get("attributes") or {}).get("holders") or []
        else:
            holder_items = [
                (item.get("attributes") or {}) if isinstance(item, dict) else {}
                for item in data
            ]
        rows = []
        for a in holder_items:
            rows.append(
                {
                    "address": a.get("address"),
                    "amount": _f(a.get("amount")),
                    "percentage": _f(a.get("percentage")),
                    "is_contract": a.get("is_contract"),
                    "label": a.get("label"),
                }
            )
        pack["top_holders"] = rows
    except Exception as exc:
        # Optional enrichment: any failure here (API error or an
        # unexpected payload shape) degrades to the distribution
        # percentages instead of failing the whole report.
        pack["errors"].append(f"top holders list unavailable: {exc}")

    # 5) Core CoinGecko coin data, when the token is listed there.
    pack["coin"] = None
    coin_id = pack["token"]["coingecko_coin_id"]
    if coin_id:
        try:
            c = client.coin_by_id(coin_id)
            md = c.get("market_data") or {}
            pack["coin"] = {
                "id": coin_id,
                "market_cap_rank": c.get("market_cap_rank"),
                "categories": c.get("categories") or [],
                "genesis_date": c.get("genesis_date"),
                "ath_usd": _f((md.get("ath") or {}).get("usd")),
                "ath_change_percentage": _f(
                    (md.get("ath_change_percentage") or {}).get("usd")
                ),
                "atl_usd": _f((md.get("atl") or {}).get("usd")),
            }
        except CoinGeckoError as exc:
            pack["errors"].append(f"coin data unavailable: {exc}")

    return pack
