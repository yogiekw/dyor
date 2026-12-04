# DYOR — Superteam Submission Checklist

**Listing:** Superteam Earn — "Long Tail — AI Agents with CoinGecko Data"
**Deadline:** **15 Dec 2026, 23:59 UTC** (= 16 Dec 2026, 06:59 WIB)
**Submission fields on Superteam:** project link + tweet link.

## Already done

- [x] DYOR CLI (`dyor.py`) — fetch → deterministic scoring → templated memo;
      smoke-tested live on USDC (3 Dec 2026, memo generated, exit 0).
- [x] Telegram bot **@dyorcheck_bot** live (systemd service `dyor-bot`),
      same pipeline via `build_report()`.
- [x] README with "How CoinGecko API is used", "How Solana is used",
      scoring description, and "Data by CoinGecko API" attribution.
- [x] Live sample memos + data packs in `samples/` (USDC, JUP, new token).
- [x] Demo video script written (`DEMO-SCRIPT.md`).

## Remaining before submitting

- [x] **Public repo** — DONE 4 Dec 2026: https://github.com/yogiekw/dyor
      (19 files pushed, initial commit 7adf89c). No secrets in the repo:
      the Telegram token and any API key stay out (keys are read from
      environment variables only). → this URL is the **project link**.
- [x] **Demo video** — DONE 4 Dec 2026: phone screen recording (52 s,
      within the listing's max-3-minutes rule) posted on X inside the
      announcement tweet and linked from the repo README, with two
      screenshots from it in `docs/`.
- [x] **Announcement tweet** — DONE 4 Dec 2026:
      https://x.com/Yogiekw/status/2128810410149306481 — what DYOR does,
      the demo video, @dyorcheck_bot, "Data by CoinGecko API", the repo
      link, tags @superteam and @coingecko_api.
      → this URL is the **tweet link**.
- [x] **Superteam submission** — DONE 4 Dec 2026: submitted with
      project link = the public repo URL and tweet link = the
      announcement tweet URL. Confirmation shown: "Submission
      Received! … Your submission has been received and is awaiting
      review." Winners are announced 22 Dec 2026.

## Resolved

- [x] **Analyst API key activation** — resolved 4 Dec 2026. The key was
      live all along; the stored copy differed from the working string.
      After re-entering it from the docs-playground-verified source,
      `/ping` and `top_holders` return 200. DYOR now runs the full Pro
      path by default, the README status note was updated, and all three
      samples were regenerated on the Pro path (usdc.json carries the
      real 10-row top-holder list).
