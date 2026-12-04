"""Deterministic red-flag scoring for DYOR.

Every rule reads only numbers that are present in the data pack; a rule
whose inputs are missing simply does not fire. Each fired rule produces a
flag with a severity and the exact figures behind it, so the memo can show
its working. Points are summed into a 0-100 risk score (higher = riskier)
and mapped to a grade.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional

SEVERITY_POINTS = {"critical": 30, "high": 20, "medium": 10, "low": 5}


@dataclass
class Flag:
    code: str
    severity: str  # critical | high | medium | low
    title: str
    detail: str  # templated from fetched numbers only
    points: int = field(init=False)

    def __post_init__(self):
        self.points = SEVERITY_POINTS[self.severity]


@dataclass
class Positive:
    code: str
    title: str
    detail: str


@dataclass
class ScoreResult:
    risk_score: int
    grade: str  # LOW | MODERATE | HIGH | EXTREME
    flags: list[Flag]
    positives: list[Positive]
    derived: dict  # ratios etc. computed from the pack, reused by the memo


def _grade(score: int) -> str:
    if score >= 60:
        return "EXTREME"
    if score >= 40:
        return "HIGH"
    if score >= 20:
        return "MODERATE"
    return "LOW"


def _age_days(pack: dict) -> Optional[float]:
    raw = pack.get("earliest_pool_created_at")
    if not raw:
        return None
    try:
        created = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None
    delta = datetime.now(timezone.utc) - created
    return max(delta.total_seconds() / 86400.0, 0.0)


def score_token(pack: dict) -> ScoreResult:
    t = pack["token"]
    info = pack["info"]
    flags: list[Flag] = []
    positives: list[Positive] = []
    derived: dict = {}

    fdv = t.get("fdv_usd")
    liq = t.get("total_reserve_in_usd")
    vol24 = t.get("volume_usd_h24")
    change24 = t.get("price_change_h24")

    # --- derived ratios ---------------------------------------------------
    if liq is not None and fdv:
        derived["liquidity_fdv_pct"] = liq / fdv * 100.0
    if vol24 is not None and fdv:
        derived["volume_fdv_ratio"] = vol24 / fdv
    age = _age_days(pack)
    derived["age_days"] = age
    top_pool = pack.get("top_pool")
    if top_pool and liq:
        derived["top_pool_liquidity_share_pct"] = (
            (top_pool.get("reserve_in_usd") or 0) / liq * 100.0
        )

    # --- holder concentration --------------------------------------------
    top10 = info.get("dist_top_10")
    if top10 is not None:
        conc_note = ""
        if (info.get("holder_count") or 0) >= 100_000:
            conc_note = (" For established tokens this figure typically "
                         "includes exchange, treasury and vesting wallets, "
                         "which this API tier does not label.")
        if top10 >= 50:
            flags.append(Flag("holder_concentration", "critical",
                              "Extreme holder concentration",
                              f"Top 10 holders control {top10:.1f}% of supply.{conc_note}"))
        elif top10 >= 30:
            flags.append(Flag("holder_concentration", "high",
                              "High holder concentration",
                              f"Top 10 holders control {top10:.1f}% of supply.{conc_note}"))
        elif top10 >= 15:
            flags.append(Flag("holder_concentration", "medium",
                              "Notable holder concentration",
                              f"Top 10 holders control {top10:.1f}% of supply.{conc_note}"))
        else:
            positives.append(Positive("holder_distribution", "Distributed supply",
                                      f"Top 10 holders control only {top10:.1f}% of supply."))
    top1 = None
    if pack.get("top_holders"):
        top1 = pack["top_holders"][0].get("percentage")
    if top1 is not None and top1 >= 20:
        flags.append(Flag("whale_holder", "high", "Single dominant holder",
                          f"The largest single wallet holds {top1:.1f}% of supply."))

    holders = info.get("holder_count")
    if holders is not None:
        if holders < 100:
            flags.append(Flag("few_holders", "high", "Very few holders",
                              f"Only {holders} holder wallets reported."))
        elif holders < 500:
            flags.append(Flag("few_holders", "medium", "Small holder base",
                              f"Only {holders} holder wallets reported."))
        elif holders >= 10000:
            positives.append(Positive("many_holders", "Broad holder base",
                                      f"{holders:,} holder wallets reported."))

    # --- liquidity ---------------------------------------------------------
    if liq is not None:
        if liq < 10_000:
            flags.append(Flag("thin_liquidity", "high", "Very thin liquidity",
                              f"Total DEX liquidity is ${liq:,.0f} across all pools."))
        elif liq < 50_000:
            flags.append(Flag("thin_liquidity", "medium", "Thin liquidity",
                              f"Total DEX liquidity is ${liq:,.0f} across all pools."))
        elif liq >= 1_000_000:
            positives.append(Positive("deep_liquidity", "Deep liquidity",
                                      f"Total DEX liquidity is ${liq:,.0f}."))
    liq_ratio = derived.get("liquidity_fdv_pct")
    # The ratio only bites when absolute liquidity is also limited — a token
    # with eight figures of DEX liquidity is not exit-constrained whatever
    # the ratio says (e.g. USDC: $304M liquidity vs a multi-billion FDV).
    if liq_ratio is not None and liq is not None and liq < 10_000_000:
        if liq_ratio < 2:
            flags.append(Flag("low_liquidity_ratio", "high",
                              "Liquidity is tiny next to valuation",
                              f"Liquidity equals {liq_ratio:.2f}% of FDV."))
        elif liq_ratio < 5:
            flags.append(Flag("low_liquidity_ratio", "medium",
                              "Liquidity is small next to valuation",
                              f"Liquidity equals {liq_ratio:.2f}% of FDV."))

    # --- age ---------------------------------------------------------------
    if age is not None:
        if age < 1:
            flags.append(Flag("brand_new", "high", "Brand-new market",
                              f"Earliest tracked pool is {age * 24:.0f} hours old."))
        elif age < 7:
            flags.append(Flag("very_young", "medium", "Very young market",
                              f"Earliest tracked pool is {age:.1f} days old."))
        elif age < 30:
            flags.append(Flag("young", "low", "Young market",
                              f"Earliest tracked pool is {age:.0f} days old."))
        elif age >= 365:
            positives.append(Positive("established", "Established market",
                                      f"Earliest tracked pool is {age / 365.25:.1f} years old."))

    # --- volume patterns ---------------------------------------------------
    vol_ratio = derived.get("volume_fdv_ratio")
    if vol24 is not None:
        if vol24 < 100:
            flags.append(Flag("dead_volume", "high", "Almost no trading",
                              f"24h volume is ${vol24:,.0f}."))
        elif vol24 < 5_000:
            flags.append(Flag("low_volume", "medium", "Low trading volume",
                              f"24h volume is ${vol24:,.0f}."))
    if vol_ratio is not None and vol_ratio > 3:
        flags.append(Flag("extreme_churn", "medium", "Extreme volume churn",
                          f"24h volume is {vol_ratio:.1f}x the entire FDV — "
                          "a pattern consistent with wash trading or a frenzy."))
    if top_pool:
        buys, sells = top_pool.get("buys_h24"), top_pool.get("sells_h24")
        if buys and sells and sells > 2 * buys and sells >= 50:
            flags.append(Flag("sell_pressure", "medium", "Heavy sell pressure",
                              f"Top pool saw {sells} sells vs {buys} buys in 24h."))

    # --- price volatility --------------------------------------------------
    if change24 is not None:
        if abs(change24) > 100:
            flags.append(Flag("extreme_move", "high", "Extreme 24h price move",
                              f"Price moved {change24:+.1f}% in 24h."))
        elif abs(change24) > 50:
            flags.append(Flag("big_move", "medium", "Large 24h price move",
                              f"Price moved {change24:+.1f}% in 24h."))

    # --- authorities / honeypot (only when the API reports them) ----------
    # For fiat-backed stablecoins the issuer keeping mint/freeze authority
    # is the regulatory design, not a hidden rug switch — same facts, lower
    # severity, and the memo says why. Category comes from CoinGecko data.
    categories = ((pack.get("coin") or {}).get("categories")) or []
    is_stablecoin = any("stablecoin" in c.lower() for c in categories)
    auth_severity = "low" if is_stablecoin else "high"
    auth_note = (" This is the issuer's regulatory design for a fiat-backed "
                 "stablecoin." if is_stablecoin else "")
    if info.get("is_honeypot") is True:
        flags.append(Flag("honeypot", "critical", "Flagged as honeypot",
                          "CoinGecko data marks this token as a honeypot."))
    if info.get("mint_authority") is True:
        flags.append(Flag("mint_authority", auth_severity,
                          "Mint authority still active",
                          "New supply can still be minted by the authority "
                          "holder." + auth_note))
    if info.get("freeze_authority") is True:
        flags.append(Flag("freeze_authority", auth_severity,
                          "Freeze authority still active",
                          "The authority holder can freeze token accounts."
                          + auth_note))
    if info.get("mint_authority") is False and info.get("freeze_authority") is False:
        positives.append(Positive("authorities_revoked", "Authorities revoked",
                                  "Mint and freeze authorities are reported as revoked/none."))

    # --- GeckoTerminal score ------------------------------------------------
    gt = t.get("gt_score")
    if gt is not None:
        if gt < 30:
            flags.append(Flag("low_gt_score", "medium", "Low GeckoTerminal score",
                              f"GT score is {gt:.0f}/100."))
        elif gt >= 70:
            positives.append(Positive("high_gt_score", "Strong GeckoTerminal score",
                                      f"GT score is {gt:.0f}/100."))

    # --- pool structure ------------------------------------------------------
    share = derived.get("top_pool_liquidity_share_pct")
    if share is not None and pack.get("pool_count", 0) > 1 and share > 90:
        flags.append(Flag("single_pool", "medium", "Liquidity in one pool",
                          f"One pool holds {share:.0f}% of all liquidity."))
    if t.get("coingecko_coin_id"):
        positives.append(Positive("cg_listed", "Listed on CoinGecko",
                                  f"CoinGecko coin id: {t['coingecko_coin_id']}."))
    if info.get("websites"):
        positives.append(Positive("has_website", "Project website listed",
                                  f"{info['websites'][0]}"))

    score = min(sum(f.points for f in flags), 100)
    return ScoreResult(
        risk_score=score,
        grade=_grade(score),
        flags=sorted(flags, key=lambda f: -f.points),
        positives=positives,
        derived=derived,
    )
