# Content Lab

A content factory that turns reusable parts into finished, ready-to-post reels, learns
from what performs, and gets cheaper with every post. It is being built in stages from the
"Content Lab — full plan". The first build covers plan stages 1 to 3:

1. **Asset bank and reuse**: reusable parts with permanent ids, tags,
   compatibility, versions, rights, a full history, and a reuse-or-create decision. A
   control panel shows spend against the monthly cap and can pause everything.
2. **Reel templates and assembly**: define a reel type once and get ready-to-post
   packages out (video, cover, captions, hashtags, pinned comment, alt text, recipe), with
   rule-based quality checks.
3. **One pilot page**: @lovedripworld, with its Page DNA (drafted from screenshots and
   captions you share, approved by you), a recurring fictional couple with look references,
   3 reels a day to approve or kill, manual posting, numbers typed in 48 hours after each
   post, and progress towards 21 posted and measured reels over 7 days.

The pilot loop: **Pages → @lovedripworld → Pilot → Make today's reels → watch, approve or
kill → post on Instagram → Mark posted → after 48h, Add numbers.**

**Routine** (`/routine`) lets a page plan its own next week, with storylines it comes back to.
Each page's switch is off until you turn it on: *Plan only* keeps a week planned, *Plan and make*
also makes each day's posts for you to approve. Nothing is ever posted automatically, and
anything you edit is never replanned.

**Quick Reel** (the hook-first reel maker at `/make`) stays as its own tool. It is the seed
of the plan's end-state product, interactive reel creation. On its last screen,
**Save to @page's queue** puts the finished reel into today's pilot queue, with the same
checks and posting package as a factory-made reel.

The pre-reset repo is on the `archive/pre-reset` branch.

## Run it

You need Python 3.11+, FFmpeg, Node 22+ and pnpm 9.

```bash
# once
python -m venv .venv && . .venv/bin/activate
pip install -e packages/factory
# optional, to serve Quick Reel from the same service:
for p in shared/py core storage intelligence assets creative editing qa quick-reel; do pip install -e packages/$p; done
pnpm install

# every time
scripts/start.sh            # factory service on :8000 and the web app on :3000
```

Then open http://127.0.0.1:3000.

**On Windows**, one command does all of it, and is what the Content Lab Desktop shortcut
runs:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/start-windows.ps1
```

Each launch gets the latest `main`, installs anything new, restarts the app and opens it, so
a merged pull request is live the next time the app is opened. If the update can't be done
(offline, or an install fails), it starts the version already on the computer. Saved keys and
data in `.content-lab/` are never touched.

The servers run with no window. Add `-Stop` to the command to shut them down (the Stop
Content Lab shortcut does this); their output is in `.content-lab/logs/`.

Keys (all optional). The easy way is the **Settings** screen: paste each key, and it is
checked straight away and kept in `.content-lab/keys.json` (private to you). A saved key
wins over the shell. You can also set them in the shell before `scripts/start.sh`:

| Variable | What it turns on |
|----------|------------------|
| `GEMINI_API_KEY` | Real images for backgrounds, scene stills and characters (Nano Banana 2.1 through the `google-genai` SDK's Interactions API, `client.interactions.create`, 1K 9:16, about 2.7–3.9p a picture). Settings looks up the selected picture model for free. This checks access without testing image quota. Without it, free stand-in images are made and marked as placeholders. |
| `ANTHROPIC_API_KEY` | Claude writes reel plans and reads your page (from step 2). Without it, built-in drafts are used. |
| `CONTENT_LAB_MONTHLY_CAP_GBP` | Starting monthly cap (default £100; change it later on the control panel). |
| `CONTENT_LAB_PER_REEL_CAP_GBP` | Starting per-reel limit (default £0.10 = 10p; change it on the control panel). A reel that would go over reuses bank pictures or stops. A page's first 3 places and 3 scenes are a one-time setup cost, shown separately. |
| `CONTENT_LAB_DATA_DIR` | Where the database and files live (default `.content-lab/`). |
| `CONTENT_LAB_IMAGE_MODEL`, `CONTENT_LAB_LLM_MODEL` | Model overrides (defaults `gemini-3.1-flash-lite-image`, `claude-haiku-5-5`; change them on the Settings page). |

## Layout

| Path | What it is |
|------|------------|
| `packages/factory` | The factory service (FastAPI + SQLite): asset bank, reuse decisions, image maker, spend cap, templates, planner, renderer, checks, pages, Page DNA, cast and the pilot loop. Serves Quick Reel under `/quick-reel`. |
| `apps/web` | The web app (Next.js): control panel, pages and pilot, reels, templates, asset bank, Quick Reel. Talks to the service through `/api/factory/*`. |
| `packages/quick-reel` | Quick Reel's engine: hooks, choices, FFmpeg export. |
| `packages/editing`, `creative`, `qa`, `assets`, `intelligence`, `storage`, `core`, `shared/py` | Parts from the earlier project. Quick Reel uses them; the factory reuses a part only where it already does what the new design needs. |
| `packages/reel-templates` | Remotion animated-caption templates (Quick Reel's optional animated export). |

## How the asset bank decides

For every part a reel needs, the factory scores what is in the bank and picks one of:

- **reuse** the best approved match that this page hasn't used recently;
- **reuse with a change** (mirror, crop, reframe, colour grade, grain, camera move…) when the
  best match was used within its cooldown, so the reel still looks fresh;
- **make a new one** when nothing matches well and the budget allows; the new part is tagged
  and saved, so it is reused next time;
- **nothing usable** otherwise.

Rejected, retired, "looks fake", wrong-cast and expired-rights parts are never used, and
every decision lists what else was considered and why it was passed over.

## Tests

- Factory: `cd packages/factory && python -m pytest -n 2 --dist=worksteal` (with pytest-xdist installed, or omit `-n 2 --dist=worksteal` for a serial run)
- Other Python parts: install the part and its sibling deps in editable mode, then
  `pytest tests` inside its folder.
- Web: `pnpm lint`, `pnpm typecheck`, `pnpm test`.
