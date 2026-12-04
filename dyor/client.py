"""CoinGecko API client for DYOR.

Key handling:
- If COINGECKO_API_KEY is set, requests go to the CoinGecko API with the
  key attached (demo key -> api.coingecko.com + x-cg-demo-api-key header;
  set COINGECKO_API_PRO=1 for a paid key -> pro-api.coingecko.com +
  x-cg-pro-api-key header).
- If no env key is set, the client tries the Muse vault connector
  custom.coingecko first (the hackathon Analyst key, verified live
  4 Dec 2026) and uses its credential surrogate as a pro key; failing
  that it tries custom.coingecko-demo the same way. The real key is
  swapped in by the credential layer on requests to the registered
  CoinGecko hosts. If both fail, the client runs keyless.
- The Demo plan does NOT include CoinGecko's onchain namespace (verified
  3 Dec 2026: HTTP 401 on /onchain/.../top_holders with a valid demo
  key), so onchain data always comes from the keyless GeckoTerminal
  public API (api.geckoterminal.com/api/v2) — CoinGecko's own DEX data
  product, same JSON:API shape for token / info / pools — unless a paid
  (pro) key is configured. Core market endpoints (/coins/{id}) use
  api.coingecko.com, authenticated when a key is available.

All requests are spaced out and retried with backoff on HTTP 429, because
both keyless tiers are rate-limited per IP.
"""

from __future__ import annotations

import os
import time
from typing import Any, Optional

import requests

CG_PUBLIC_BASE = "https://api.coingecko.com/api/v3"
CG_PRO_BASE = "https://pro-api.coingecko.com/api/v3"
GT_BASE = "https://api.geckoterminal.com/api/v2"

USER_AGENT = "dyor-agent/0.1 (Superteam Long Tail hackathon build)"


class CoinGeckoError(Exception):
    """Raised when an endpoint fails after retries."""

    def __init__(self, message: str, status: Optional[int] = None):
        super().__init__(message)
        self.status = status


def _vault_pro_key() -> Optional[str]:
    """Return the custom.coingecko credential surrogate, if available.

    Same mechanism as _vault_demo_key, for the hackathon Analyst (pro)
    key. The surrogate is swapped for the stored key on requests to
    pro-api.coingecko.com by the credential layer.
    """
    try:
        import sys

        sys.path.insert(0, "/opt/muse/skills/custom-connector-setup/bin")
        from dynamic_credentials import dynamic_credential_entry

        entry = dynamic_credential_entry("custom.coingecko", "access_token")
        surrogate = str(entry.get("surrogate", "")).strip()
        return surrogate or None
    except Exception:
        return None


def _vault_demo_key() -> Optional[str]:
    """Return the custom.coingecko-demo credential surrogate, if available.

    The surrogate is not the real key; the credential layer swaps it for
    the stored Demo key on requests to api.coingecko.com. Any failure
    (connector missing, authd down) returns None and the client simply
    runs keyless, exactly as before.
    """
    try:
        import sys

        sys.path.insert(0, "/opt/muse/skills/custom-connector-setup/bin")
        from dynamic_credentials import dynamic_credential_entry

        entry = dynamic_credential_entry("custom.coingecko-demo", "access_token")
        surrogate = str(entry.get("surrogate", "")).strip()
        return surrogate or None
    except Exception:
        return None


class CoinGeckoClient:
    def __init__(
        self,
        api_key: Optional[str] = None,
        pro: Optional[bool] = None,
        min_interval: Optional[float] = None,
        max_retries: int = 4,
        session: Optional[requests.Session] = None,
    ):
        self.api_key = api_key if api_key is not None else os.environ.get("COINGECKO_API_KEY")
        from_vault_pro = False
        if not self.api_key:
            self.api_key = _vault_pro_key()
            from_vault_pro = bool(self.api_key)
        if not self.api_key:
            self.api_key = _vault_demo_key()
        if pro is None:
            pro = os.environ.get("COINGECKO_API_PRO", "").lower() in ("1", "true", "yes") or from_vault_pro
        self.pro = bool(pro and self.api_key)
        # Keyless tiers share a small per-IP budget; be polite.
        if min_interval is None:
            min_interval = 0.3 if self.api_key else 3.0
        self.min_interval = min_interval
        self.max_retries = max_retries
        self.session = session or requests.Session()
        self.session.headers.update({"User-Agent": USER_AGENT, "Accept": "application/json"})
        if self.api_key:
            header = "x-cg-pro-api-key" if self.pro else "x-cg-demo-api-key"
            self.session.headers.update({header: self.api_key})
        self._last_call = 0.0

    # -- low level ---------------------------------------------------------

    @property
    def cg_base(self) -> str:
        return CG_PRO_BASE if self.pro else CG_PUBLIC_BASE

    def _get(self, base: str, path: str, params: Optional[dict] = None) -> Any:
        url = f"{base}{path}"
        last_exc: Optional[Exception] = None
        for attempt in range(self.max_retries + 1):
            wait = self.min_interval - (time.time() - self._last_call)
            if wait > 0:
                time.sleep(wait)
            try:
                resp = self.session.get(url, params=params, timeout=30)
            except requests.RequestException as exc:  # network hiccup
                last_exc = exc
                time.sleep(min(2 ** attempt * 2, 30))
                continue
            finally:
                self._last_call = time.time()
            if resp.status_code == 429:
                retry_after = resp.headers.get("Retry-After")
                delay = float(retry_after) if retry_after else min(2 ** attempt * 5, 60)
                last_exc = CoinGeckoError(f"rate limited on {path}", status=429)
                time.sleep(delay)
                continue
            if resp.status_code >= 400:
                raise CoinGeckoError(
                    f"GET {path} failed: HTTP {resp.status_code}: {resp.text[:200]}",
                    status=resp.status_code,
                )
            return resp.json()
        raise CoinGeckoError(
            f"GET {path} failed after {self.max_retries + 1} attempts: {last_exc}",
            status=getattr(last_exc, "status", None),
        )

    # -- onchain (Solana) --------------------------------------------------
    # Only a paid (pro) key routes these to CoinGecko; the Demo plan
    # excludes the onchain namespace, so demo/keyless runs use
    # GeckoTerminal's keyless API, which serves the same data shape.

    def _onchain(self, path: str, params: Optional[dict] = None) -> Any:
        if self.pro:
            return self._get(self.cg_base, f"/onchain{path}", params)
        return self._get(GT_BASE, path, params)

    def onchain_token(self, network: str, address: str) -> dict:
        """Token price / FDV / market cap / volume / total liquidity."""
        return self._onchain(f"/networks/{network}/tokens/{address}")

    def onchain_token_info(self, network: str, address: str) -> dict:
        """Token metadata: description, socials, holder distribution."""
        return self._onchain(f"/networks/{network}/tokens/{address}/info")

    def onchain_token_pools(self, network: str, address: str, page: int = 1) -> dict:
        """Pools for a token, sorted by liquidity (reserve) descending."""
        return self._onchain(
            f"/networks/{network}/tokens/{address}/pools",
            params={"page": page, "sort": "h24_volume_usd_desc"},
        )

    def onchain_top_holders(self, network: str, address: str) -> dict:
        """Top holder list. Paid CoinGecko tiers only (the Demo plan
        excludes it — verified 3 Dec 2026); raises CoinGeckoError on
        demo/keyless so callers can fall back to the holder distribution
        percentages from the token-info endpoint."""
        if not self.pro:
            raise CoinGeckoError(
                "top_holders requires a paid CoinGecko plan (Analyst+)", status=401
            )
        return self._get(
            self.cg_base, f"/onchain/networks/{network}/tokens/{address}/top_holders"
        )

    # -- core market data --------------------------------------------------

    def coin_by_id(self, coin_id: str) -> dict:
        """Full coin data from the core CoinGecko API (works keyless,
        rate-limited; richer with a key)."""
        return self._get(
            self.cg_base,
            f"/coins/{coin_id}",
            params={
                "localization": "false",
                "tickers": "false",
                "market_data": "true",
                "community_data": "false",
                "developer_data": "false",
                "sparkline": "false",
            },
        )
