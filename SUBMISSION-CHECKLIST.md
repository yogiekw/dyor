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

- [ ] **Public repo** — create a public GitHub repository and push this
      project (code, README, samples, DEMO-SCRIPT.md). No secrets in the
      repo: the Telegram token and any API key stay out (keys are read
      from environment variables only). → this URL is the **project link**.
- [ ] **Demo video** — record the phone screen recording per
      `DEMO-SCRIPT.md` (60–90 s), add narration, upload it (e.g. YouTube
      unlisted or Loom) and link it from the repo README.
- [ ] **Announcement tweet** — post the submission tweet from the
      project's X account: what DYOR does, the demo video, the bot handle
      @dyorcheck_bot, "Data by CoinGecko API", and the repo link.
      → this URL is the **tweet link**.
- [ ] **Superteam submission** — open the listing and submit with:
      project link = public repo URL; tweet link = announcement tweet URL.
      Submit **before 15 Dec 2026, 23:59 UTC** — do not leave it to the
      final hour.

## Resolved

- [x] **Analyst API key activation** — resolved 4 Dec 2026. The key was
      live all along; the stored copy differed from the working string.
      After re-entering it from the docs-playground-verified source,
      `/ping` and `top_holders` return 200. DYOR now runs the full Pro
      path by default, the README status note was updated, and all three
      samples were regenerated on the Pro path (usdc.json carries the
      real 10-row top-holder list).
