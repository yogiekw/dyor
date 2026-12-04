# DYOR — Solana Token Due-Diligence Agent

Paste a Solana token mint address; DYOR fetches the token's market, pool and
holder data from the CoinGecko API, runs it through a **deterministic
red-flag scoring engine**, and writes a short due-diligence memo with a risk
grade. **Every number in the memo is templated from fetched data** — the
narrative is assembled from templates driven by the scoring output, so there
is no path by which a figure can be invented. That grounding is the product:
retail users aping into Solana tokens get raw numbers from scanners, but
nobody writes the verdict.

Built for the Superteam Earn "Long Tail — AI Agents with CoinGecko Data"
hackathon track (build window 1–15 Dec 2026; this project was created from
scratch on 3 Dec 2026).

## Demo

52-second screen recording of the live bot, posted on X:
https://x.com/Yogiekw/status/2128810410149306481

Try it yourself: [@dyorcheck_bot](https://t.me/dyorcheck_bot) on
Telegram — paste any Solana mint address.

| A Pump.fun token | USDC |
|---|---|
| ![EXTREME risk report](docs/demo-extreme.png) | ![USDC report](docs/demo-usdc.png) |

Same engine, opposite verdicts: the Pump.fun token scores **EXTREME
100/100** (1 holder, $3,909 total liquidity), while USDC scores
**MODERATE 30/100** (9.6M holders, $301M total liquidity). Data by
CoinGecko API.

## Quick start

```bash
pip install -r requirements.txt

# Works with no key (keyless fallback, thinner data — see below):
python3 dyor.py EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v

# Recommended: use your own CoinGecko key (a Demo key is fine; a Pro/Analyst
# key unlocks the top-holder list and far higher rate limits — see the
# "Analyst key status" note under "How CoinGecko API is used"):
export COINGECKO_API_KEY=CG-...            # see .env.example
python3 dyor.py JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN

# Options:
python3 dyor.py <mint> --save memo.md --json pack.json
```

Sample outputs from live runs are in [`samples/`](samples/)
(USDC, JUP, and a minutes-old Pump.fun token).

## How it works

```
mint address
  → dyor/fetch.py     data pack: token, info, pools, holders, coin data
  → dyor/scoring.py   deterministic rules → flags, positives, risk score
  → dyor/memo.py      MemoWriter interface → templated Markdown memo
  → dyor.py           CLI front-end; the Telegram bot calls the same
                      pipeline through build_report()
```

### Deterministic red-flag scoring

The scoring engine (`dyor/scoring.py`) is a fixed rule set — no model, no
randomness, no learned weights. The same data pack always produces the
same score. Each rule fires only when its inputs are present in the data
pack; a rule whose inputs are missing simply does not fire, and the memo
says so. Every fired rule contributes fixed points by severity
(critical 30, high 20, medium 10, low 5), summed and capped into a 0–100
risk score mapped to a grade: 0–19 LOW, 20–39 MODERATE, 40–59 HIGH,
60+ EXTREME. Each flag carries the exact fetched figures behind it, so the
memo shows its working.

Scoring rules (each fires only when its inputs are present in the data):
holder concentration (top-10/25 share, largest wallet), holder count,
absolute liquidity and liquidity/FDV ratio, market age (earliest pool),
24h volume level and volume/FDV churn, buy/sell imbalance in the top pool,
24h price-move size, mint/freeze authority and honeypot status (when the
API reports them), and the GeckoTerminal score. Points sum to a 0–100 risk
score → LOW / MODERATE / HIGH / EXTREME grade. Context is applied where the
data justifies it — e.g. for fiat-backed stablecoins, issuer mint/freeze
authority is scored as the regulatory design it is, not as a rug switch;
for established tokens the memo notes that top-holder figures include
exchange/treasury wallets this API tier cannot label.

## How CoinGecko API is used

CoinGecko is the project's **only** data source — remove it and the agent
has no inputs. Endpoints used:

| Endpoint | What DYOR takes from it |
|---|---|
| `GET /onchain/networks/solana/tokens/{mint}` | Price, FDV, market cap, 24h volume, total DEX liquidity, price changes, GT score |
| `GET /onchain/networks/solana/tokens/{mint}/info` | Description, socials/website, holder count + top-10/25/50/100 distribution %, mint/freeze authority, honeypot flag |
| `GET /onchain/networks/solana/tokens/{mint}/pools` | Per-pool liquidity, volume, creation date (market-age proxy), 24h buys/sells for the top pool |
| `GET /onchain/networks/solana/tokens/{mint}/top_holders` | Individual holder list (paid tiers; the memo falls back to distribution percentages without it) |
| `GET /coins/{id}` | Market-cap rank, categories (drives the stablecoin context rule), ATH context, for tokens listed on CoinGecko |

Key handling: set `COINGECKO_API_KEY` (Demo key → `api.coingecko.com` +
`x-cg-demo-api-key`; paid key → set `COINGECKO_API_PRO=1` for
`pro-api.coingecko.com`).

**Analyst key status:** the hackathon Analyst (Pro) key issued to this
project is **live** — verified 4 Dec 2026, with `/ping` and
`/onchain/networks/solana/tokens/{mint}/top_holders` both returning 200.
The production deployment resolves that key automatically and runs the
full Pro path: onchain calls, including `top_holders`, go to
`pro-api.coingecko.com`, and the sample memos in `samples/` were
generated on it. To run the same path with your own key, set
`COINGECKO_API_KEY` + `COINGECKO_API_PRO=1`. The keyless fallback
described below remains for runs without any key.

**Without a key**, CoinGecko's onchain endpoints
refuse requests (HTTP 401), so the client falls back to the keyless
**GeckoTerminal public API** — CoinGecko's own DEX-data product, which
serves the same onchain data in the same shape — while core `/coins/{id}`
calls still go to `api.coingecko.com`. For brand-new tokens whose
token-level aggregates lag, liquidity/volume are summed from the individual
pool records and the memo discloses that. All requests are spaced and
retried with backoff on HTTP 429.

## How Solana is used

Solana is the subject of every report, not a bolt-on:

- The input **is a Solana mint address** (base58-validated).
- All onchain data is **Solana onchain data** served by CoinGecko with
  network `solana`: Solana DEX pools (Raydium, Orca, Meteora, Pump.fun…),
  their liquidity and trade flow, and Solana token holder distribution.
- The risk model is Solana-specific: SPL mint/freeze authority status,
  Pump.fun-style launch patterns (minutes-old pools, thin bonding-curve
  liquidity), and Solana DEX liquidity depth.

## Honest limits

The memo has a "What this report cannot tell you" section for a reason:
CoinGecko data does not include contract audits, team identity or vesting
schedules; authority status is only scored when the API reports it; and
GeckoTerminal undercounts some DLMM (bin-based) liquidity. DYOR says what
the data proves and labels the rest as unknown.

## Layout

```
dyor.py            CLI entry point (+ build_report() for other front-ends)
telegram_bot.py    Telegram front-end (long polling, same pipeline)
dyor/client.py     CoinGecko client (key-aware, GeckoTerminal fallback)
dyor/fetch.py      data-pack assembly for one mint
dyor/scoring.py    deterministic red-flag scoring engine
dyor/memo.py       MemoWriter interface + template writer (LLM writer can
                   plug into the same interface later)
dyor/tgclient.py   Telegram Bot API client (token via Muse connection)
samples/           live sample memos + raw data packs
```

## Telegram bot (live)

The bot is **@dyorcheck_bot** (t.me/dyorcheck_bot). How it works:
`telegram_bot.py` long-polls the Telegram Bot API for new messages. Any
message containing a base58 string (32–44 chars) is treated as a Solana
mint address; the bot sends a "typing" indicator, runs the exact same
pipeline as the CLI (`build_report()` → fetch → score → templated memo),
and replies with the memo as plain text, split into ≤3,900-character
chunks to fit Telegram's message limit. `/start` and `/help` return usage
instructions (including a copy-paste USDC example mint); a message with no
valid mint gets a short explanation instead of an error. If a report
cannot be built (unknown token, data source busy), the bot replies with a
friendly failure message and keeps running — one bad message never kills
the loop.

It runs as the `dyor-bot` systemd service on the host:

```
systemctl status dyor-bot
journalctl -u dyor-bot -f
```

The bot token is never stored in this repo. It lives in the registered
Muse connection `custom.telegram-bot` and `dyor/tgclient.py` reaches it
through a credential surrogate at request time.

## Next steps (planned)

Shareable web report pages, category comparables via `/coins/megafilter`
on the Analyst key, and an optional LLM memo writer behind the existing
`MemoWriter` interface (with numbers still injected from the data pack,
never generated).

---

Data by CoinGecko API. DYOR produces due-diligence summaries, not financial advice.
