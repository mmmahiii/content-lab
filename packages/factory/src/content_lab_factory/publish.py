"""Instagram outbox. Only a fresh, committed fetching -> sending transition may publish."""

import http.client
import json
import re
import threading
import time
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

from content_lab_factory import delivery, own_results, post_video
from content_lab_factory.db import now_iso
from content_lab_factory.keys import PageTokens

_worker = threading.Lock()
DEFAULT = {str(day): "18:00" for day in (0, 2, 4, 6)}
PATIENCE = 720  # a new sharing address can take ten minutes to work
NOT_ALLOWED = (3, 10, 190, 200)
CHECK = "Check this one on Instagram before doing anything else."


class FetchFailed(Exception):
    """A known failure before publishing. Safe to create a fresh container."""


class PostingError(ValueError):
    pass


def settings(db, page):
    return {"mode": "off", "slots": DEFAULT, **(db.get_setting("posting:" + page) or {})}


def configure(f, page, mode, slots, confirmed):
    with f.db.tx():
        if mode != "off" and not connected(f, page):
            raise PostingError("Connect this page for posting in Settings first.")
        before = settings(f.db, page)
        if mode == "auto" and before["mode"] != "auto" and not confirmed:
            raise PostingError("Confirm that new reels can go live without your approval.")
        if (
            mode not in ("off", "approve", "auto")
            or not slots
            or any(
                not re.fullmatch("[0-6]", d) or not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", t)
                for d, t in slots.items()
            )
        ):
            raise PostingError("Choose at least one day and time.")
        if before["mode"] != mode:
            f.db.execute("DELETE FROM auto_candidates WHERE page_id=?", (page,))
            f.db.execute(
                "DELETE FROM instagram_posts WHERE page_id=? AND state IN ('queued','retry') AND (kind='auto' OR ?='off')",
                (page, mode),
            )
        f.db.set_setting("posting:" + page, {"mode": mode, "slots": slots})
        if before["slots"] != slots:
            rows = f.db.all(
                "SELECT reel_id FROM instagram_posts WHERE page_id=? AND state='queued' AND kind IN ('slot','auto','repost') ORDER BY scheduled",
                (page,),
            )
            f.db.execute(
                "UPDATE instagram_posts SET scheduled='' WHERE page_id=? AND state='queued' AND kind IN ('slot','auto','repost')",
                (page,),
            )
            for row in rows:
                update(f.db, row["reel_id"], scheduled=next_slot(f.line, page))


def connected(f, page):
    p = f.pages.require(page)
    state = f.db.get_setting("own_results:" + page) or {}
    return (
        not p["test_page"]
        and state.get("can_post")
        and "@" + state.get("username", "") == p["handle"].lower()
        and page in PageTokens(f.config.data_dir).all()
    )


def next_slot(line, page):
    slots = settings(line.db, page)["slots"]
    now = datetime.now(ZoneInfo(line.config.timezone))
    day = now.date()
    while True:
        clock = slots.get(str(day.weekday()))
        if clock:
            at = datetime.fromisoformat(f"{day}T{clock}").replace(tzinfo=now.tzinfo)
            stamp = at.astimezone(UTC).isoformat(timespec="seconds")
            if at > now and not line.db.scalar(
                "SELECT 1 FROM instagram_posts WHERE page_id=? AND scheduled=?", (page, stamp)
            ):
                return stamp
        day += timedelta(days=1)


def caption(plan):
    body = (plan.get("captions") or [""])[0]
    raw = re.findall(r"#(\w+)", body) + list(plan.get("hashtags") or [])
    tags = list(dict.fromkeys("".join(re.findall(r"\w+", t)) for t in raw))
    suffix = " ".join("#" + t for t in list(filter(None, tags))[:5])[:2200]
    text = re.sub(r"#\w+", "", body).strip()
    room = max(0, 2198 - len(suffix))
    if len(text) > room:  # shorten the story, never the sources it ends with
        at = text.rfind("\nSources:")
        sources = text[at:] if at >= 0 and len(text) - at < room else ""
        text = text[: room - len(sources)].rstrip() + sources
    return (text + "\n\n" + suffix).strip()


def row(db, rid):
    return db.one("SELECT * FROM instagram_posts WHERE reel_id=?", (rid,))


def update(db, rid, **fields):
    columns = ",".join(k + "=?" for k in fields)
    db.execute(f"UPDATE instagram_posts SET {columns} WHERE reel_id=?", (*fields.values(), rid))

    if fields.get("state") == "posted" and rid.startswith("RP_"):
        db.execute(
            """UPDATE repost_items SET credited=1 WHERE id=? AND
            substr((SELECT caption FROM instagram_posts WHERE reel_id=?), -length('Credit: @' || handle)) = 'Credit: @' || handle""",
            (rid, rid),
        )


def busy(db, rid):
    return (row(db, rid) or {}).get("state") in ("fetching", "sending", "check", "posted")


def family(db, rid):
    """Every other reel made again from the same first one, or that first one itself."""

    made_from = {
        r["key"].removeprefix("redo_of:"): str(db.get_setting(r["key"]))
        for r in db.all("SELECT key FROM settings WHERE key LIKE 'redo_of:%'")
    }

    def first(one):
        seen = {one}
        while (one := made_from.get(one, one)) not in seen:
            seen.add(one)
        return one

    root = first(rid)
    return {r for r in {*made_from, *made_from.values()} if first(r) == root} - {rid}


def _words(plan):
    """What a reel says and shows, to tell another go at the same script from a new one."""

    beats = (plan or {}).get("beats") or []
    return " ".join(" ".join(f"{b.get('say') or ''} {b.get('text') or ''}" for b in beats).casefold().split())


def same_reel_out(db, rid):
    """Another go at this very reel (a redo with the same words) that is posted or about to be, if there is one."""

    words = _words((db.one("SELECT plan FROM reels WHERE id=?", (rid,)) or {}).get("plan"))
    if not words:
        return None
    for other in sorted(family(db, rid)):
        reel = db.one("SELECT plan, status FROM reels WHERE id=?", (other,))
        if not reel or _words(reel["plan"]) != words:
            continue
        job = row(db, other)
        if reel["status"] == "posted" or (job and job["state"] not in ("failed", "tested")):
            return other
    return None


def already(other):
    return f"This is the same reel as {other}, which is already posted or waiting to be. Take that one off first if you want this one instead."


def insert(line, reel, page, kind, text):
    if kind == "repost":
        from content_lab_factory import reposts

        saved = line.db.one(
            "SELECT * FROM repost_items WHERE id=? AND page_id=? AND stage='ready'",
            (reel["id"], page),
        )
        if (
            not saved
            or not reposts.permitted(line.db, saved)
            or not (saved["demand"] or reposts.options(line.db, page)["enabled"])
        ):
            raise PostingError("Reposting needs current permission.")
        text = saved["caption"]
    when = now_iso() if kind in ("now", "test") else next_slot(line, page)
    line.db.execute(
        "INSERT INTO instagram_posts(reel_id,page_id,kind,scheduled,caption,state) VALUES(?,?,?,?,?,'queued')",
        (reel["id"], page, kind, when, text),
    )


def approved(line, reel):
    page = reel["page_id"]
    if not page or settings(line.db, page)["mode"] == "off":
        return
    if not row(line.db, reel["id"]):
        insert(line, reel, page, "slot", caption(reel["plan"]))


def automatic(f):
    with f.db.tx():
        for item in f.db.all(
            "SELECT c.* FROM auto_candidates c JOIN reels r ON r.id=c.reel_id WHERE r.status NOT IN ('queued','planning','rendering')"
        ):
            rid, page = item["reel_id"], item["page_id"]
            reel = f.line.require(rid)
            f.db.execute("DELETE FROM auto_candidates WHERE reel_id=?", (rid,))
            if (
                settings(f.db, page)["mode"] == "auto"
                and reel["page_id"] == page
                and reel["status"] == "ready"
                and reel["qa"].get("postable") is True
                and reel["qa"].get("findings") == []
                and reel["package_dir"]
                and not row(f.db, rid)
                and not same_reel_out(f.db, rid)
                and connected(f, page)
            ):
                f.db.execute(
                    "UPDATE reels SET status='approved',updated_at=? WHERE id=?", (now_iso(), rid)
                )
                f.db.log_event(rid, "approved", {"automatic": True})
                insert(f.line, reel, page, "auto", caption(reel["plan"]))


def action(f, rid, page, kind, text, move=False, replace=False):
    with f.db.tx():
        reel = f.line.require(rid)
        old = row(f.db, rid)
        if kind == "notposted":
            if not old or old["state"] != "check" or old["media_id"]:
                raise PostingError("Instagram has this reel. Use Mark posted with its link.")
            update(
                f.db,
                rid,
                state="failed",
                container_id=None,
                error="You checked: it isn’t on Instagram. You can post it again.",
            )
            return
        if busy(f.db, rid):
            raise PostingError("This reel is being sent or already went out.")
        if kind == "remove":
            f.db.execute("DELETE FROM instagram_posts WHERE reel_id=?", (rid,))
            return
        if len(text) > 2200 or len(re.findall(r"#\w+", text)) > 5:
            raise PostingError("Use up to 2,200 characters and five hashtags.")
        if not connected(f, page):
            raise PostingError("Choose a connected page that can post.")
        if kind in ("now", "test") and (
            f.db.get_setting("stop_posting") or f.pages.require(page)["status"] == "paused"
        ):
            raise PostingError("Posting is paused. Turn it back on first.")
        if reel["status"] != "approved" or not reel["package_dir"]:
            raise PostingError("Approve this reel first.")
        if kind != "edit" and (out := same_reel_out(f.db, rid)):
            raise PostingError(already(out))
        if reel["page_id"] != page:
            if not move:
                raise PostingError("Confirm the move first.")
            f.db.execute(
                "UPDATE reels SET page_id=?,updated_at=? WHERE id=?", (page, now_iso(), rid)
            )
        if kind == "edit" and old and old["page_id"] == page:
            update(f.db, rid, caption=text)
            return
        if kind not in ("slot", "now", "test"):
            raise PostingError("Choose how to post.")
        if kind == "slot" and settings(f.db, page)["mode"] == "off":
            raise PostingError("Turn on posting in Today first.")
        if kind == "test" and old and old["state"] in ("queued", "retry") and not replace:
            raise PostingError("Remove the scheduled post before testing.")
        f.db.execute("DELETE FROM instagram_posts WHERE reel_id=?", (rid,))
        insert(f.line, reel, page, kind, text)


def post(path, fields, token):
    conn = http.client.HTTPSConnection("graph.instagram.com", timeout=30)
    try:
        conn.request(
            "POST",
            own_results.API + path,
            urlencode(fields),
            {
                "Authorization": "Bearer " + token,
                "Content-Type": "application/x-www-form-urlencoded",
            },
        )
        return json.loads(conn.getresponse().read())
    finally:
        conn.close()


def identifier(data):
    value = str(data["id"])
    if not re.fullmatch(r"\d{1,32}", value):
        raise ValueError
    return value


def get(path, fields, token):
    return own_results._checked(own_results._get(own_results.API + path, {"fields": fields}, token))


def status(container, token):
    return get(container, "status_code,status", token)["status_code"]


def reason(container, token):
    """Instagram's own error number, so a failed video can be looked up."""

    try:
        found = re.search(r"\b\d{7}\b", get(container, "status", token).get("status") or "")
        return found[0] if found else ""
    except Exception:  # noqa: BLE001 - the stored state decides what is safe next
        return ""


def create(ig, fields, token):
    data = post(ig + "/media", fields, token)
    error = data.get("error")
    if error:
        if error.get("code") in NOT_ALLOWED:
            raise PostingError("Instagram refused this connection. Reconnect the page in Settings.")
        raise FetchFailed(str(int(error.get("error_subcode") or error.get("code") or 0)))
    return identifier(data)


def wait(f, job, container, token):
    end = time.monotonic() + 600
    while time.monotonic() < end:
        code = status(container, token)
        if code == "FINISHED":
            return
        if code in ("ERROR", "EXPIRED"):
            raise FetchFailed(reason(container, token))
        if code != "IN_PROGRESS":
            raise PostingError(CHECK)
        if stopped(f, job):
            raise PostingError("Posting stopped. Add this reel again when ready.")
        time.sleep(30)
    raise FetchFailed


def stopped(f, job):
    page = job["page_id"]
    if job["kind"] == "repost":
        from content_lab_factory import reposts

        return not reposts.can_send(f, job)
    mode = settings(f.db, page)["mode"]
    reel = f.line.require(job["reel_id"])
    return (
        f.db.get_setting("stop_posting")
        or f.pages.require(page)["status"] == "paused"
        or not connected(f, page)
        or reel["status"] != "approved"
        or reel["page_id"] != page
        or (job["kind"] == "auto" and mode != "auto")
        or (job["kind"] == "slot" and mode == "off")
    )


def receipt(f, rid, media, token):
    data = get(media, "permalink,timestamp", token)
    link = data["permalink"]
    if token in link or not re.fullmatch(
        r"https://(?:www\.)?instagram\.com/(?:[\w.]+/)?(?:reel|reels|p)/[\w-]+/?", link
    ):
        raise ValueError
    with f.db.tx():
        if row(f.db, rid)["kind"] == "repost":
            # Instagram writes +0000, which SQLite can't read, so the weekly limit would miss it.
            at = datetime.fromisoformat(data["timestamp"]).astimezone(UTC).isoformat()
            update(f.db, rid, state="posted", posted_at=at, permalink=link, error=None)
            return
        f.pilot.mark_posted(rid, post_url=link, posted_at=data["timestamp"])


def send(f, job, ig, token):
    rid = job["reel_id"]
    if job["kind"] == "test":
        update(f.db, rid, state="tested", error=None)
        return
    with f.db.tx():
        if stopped(f, job) or PageTokens(f.config.data_dir).all().get(job["page_id"]) != token:
            raise PostingError("Posting stopped. Add this reel again when ready.")
        if job["kind"] == "repost":
            from content_lab_factory import reposts

            item = f.db.one("SELECT * FROM repost_items WHERE id=?", (rid,))
            if reposts.final_caption(f.db, item) != job["caption"]:
                # Instagram containers have immutable captions. Rebuild before sending.
                retry(f, rid)
                return
        if not f.db.execute(
            "UPDATE instagram_posts SET state='sending' WHERE reel_id=? AND state='fetching' AND container_id=?",
            (rid, job["container_id"]),
        ).rowcount:
            return
    # From this commit onwards even a network error may mean a public post.
    media = identifier(post(ig + "/media_publish", {"creation_id": job["container_id"]}, token))
    update(f.db, rid, media_id=media)
    receipt(f, rid, media, token)


def fetch(f, job, ig, token):
    rid = job["reel_id"]
    limit = get(ig + "/content_publishing_limit", "quota_usage,config", token)["data"][0]
    if int(limit["quota_usage"]) >= int(limit["config"]["quota_total"]):
        raise PostingError("Instagram’s posting limit is full. Try tomorrow.")
    if job["kind"] == "repost":
        from content_lab_factory import reposts

        path = reposts.path(f, rid)
        if (
            stopped(f, job)
            or not path.is_file()
            or reposts.sha256_file(path)
            != f.db.scalar("SELECT digest FROM repost_items WHERE id=?", (rid,))
        ):
            raise PostingError("Repost stopped. Check permission and the video.")
    else:
        path = f.config.files_dir / f.line.require(rid)["package_dir"] / "reel.mp4"
    with post_video.prepare(path, f.config) as (video, offset), delivery.expose(f.db, video) as url:
        fields = {
            "media_type": "REELS",
            "video_url": url,
            "caption": job["caption"],
            "share_to_feed": "true",
            "thumb_offset": offset,
            "is_ai_generated": "true",
        }
        if job["kind"] == "repost":
            fields.pop("is_ai_generated")
        # Keep one address open while it spreads: a fresh one would start the wait again.
        end = time.monotonic() + PATIENCE
        while True:
            try:
                if job["kind"] == "repost":
                    if stopped(f, job):
                        raise PostingError("Repost stopped.")
                    item = f.db.one("SELECT * FROM repost_items WHERE id=?", (rid,))
                    fields["caption"] = job["caption"] = reposts.final_caption(f.db, item)
                container = create(ig, fields, token)
                update(f.db, rid, container_id=container, caption=job["caption"])
                job["container_id"] = container
                wait(f, job, container, token)
                return
            except FetchFailed:
                if time.monotonic() >= end:
                    raise
            if stopped(f, job):
                raise PostingError("Posting stopped. Add this reel again when ready.")
            time.sleep(60)


def retry(f, rid, code=""):
    job = row(f.db, rid)
    if not job:
        return
    code = f" (Instagram code {code})" if code else ""
    if job["attempts"] >= 4:
        update(
            f.db,
            rid,
            state="failed",
            error="Instagram could not take this video. Try again later." + code,
        )
    else:
        when = datetime.now(UTC) + timedelta(minutes=(2, 5, 10)[max(0, job["attempts"] - 1)])
        update(
            f.db,
            rid,
            state="retry",
            retry_at=when.isoformat(timespec="seconds"),
            container_id=None,
            error="Instagram could not take the video yet. We’ll try again." + code,
        )


def recover(f, job):
    rid = job["reel_id"]
    token = PageTokens(f.config.data_dir).all().get(job["page_id"], "")
    if job["state"] == "fetching":
        # Publishing was never asked for, so nothing can be public and trying again is safe.
        try:
            if job["container_id"] and status(job["container_id"], token) == "FINISHED":
                name, ig = own_results.identity(token)
                if "@" + name == f.pages.require(job["page_id"])["handle"] and ig.isdecimal():
                    send(f, job, ig, token)
                    return
        except PostingError as exc:
            update(f.db, rid, state="failed", error=str(exc))
            return
        except Exception:  # noqa: BLE001 - the stored state decides what is safe next
            pass
        job = row(f.db, rid)
        if not job:
            return
        if job["state"] == "fetching":
            retry(f, rid)
            return
    if job["media_id"]:
        try:
            receipt(f, rid, job["media_id"], token)
            return
        except (OSError, http.client.HTTPException):
            return  # it is public; the next round asks for its link again
        except Exception:  # noqa: BLE001 - the stored state decides what is safe next
            pass
    update(f.db, rid, state="check", error=CHECK)


def process(f, job):
    rid = job["reel_id"]
    try:
        token = PageTokens(f.config.data_dir).all()[job["page_id"]]
        name, ig = own_results.identity(token)
        if "@" + name != f.pages.require(job["page_id"])["handle"] or not ig.isdecimal():
            raise PostingError("Reconnect the right page in Settings.")
        fetch(f, job, ig, token)
        send(f, job, ig, token)
    except FetchFailed as exc:
        retry(f, rid, str(exc))
    except (PostingError, delivery.DeliveryError, post_video.VideoError) as exc:
        update(f.db, rid, state="check" if str(exc) == CHECK else "failed", error=str(exc))
    except Exception:  # noqa: BLE001 - the stored state decides what is safe next
        current = row(f.db, rid)
        if not current:
            return
        if current["state"] == "sending" or current["container_id"]:
            recover(f, current)
        else:
            retry(f, rid)


def tick(f):
    # This factory has one Funnel listener. Never recover a job still running here.
    if not _worker.acquire(blocking=False):
        return
    try:
        _tick(f)
    finally:
        _worker.release()


def _tick(f):
    delivery.cleanup(f.db)
    for job in f.db.all("SELECT * FROM instagram_posts WHERE state IN ('fetching','sending')"):
        recover(f, job)
    automatic(f)
    with f.db.tx():
        missed = set()  # one late reel per page; the rest wait for their next free time
        cutoff = (datetime.now(UTC) - timedelta(minutes=1)).isoformat(timespec="seconds")
        chosen = None
        for job in f.db.all(
            "SELECT * FROM instagram_posts WHERE state IN ('queued','retry') AND coalesce(retry_at,scheduled)<=? ORDER BY scheduled",
            (now_iso(),),
        ):
            if stopped(f, job):
                continue
            if (
                job["kind"] in ("slot", "auto", "repost")
                and job["state"] == "queued"
                and job["scheduled"] < cutoff
            ):
                if job["page_id"] in missed:
                    update(f.db, job["reel_id"], scheduled=next_slot(f.line, job["page_id"]))
                    continue
                missed.add(job["page_id"])
            if not chosen:
                chosen = job
        if chosen:
            update(
                f.db,
                chosen["reel_id"],
                state="fetching",
                attempts=chosen["attempts"] + 1,
                error=None,
                retry_at=None,
            )
    if chosen:
        process(f, chosen)


def overview(f, page=None, rid=None):
    data = {"stopped": bool(f.db.get_setting("stop_posting")), "timezone": f.config.timezone}
    if page:
        data.update(
            settings(f.db, page),
            can_post=bool(connected(f, page)),
            queue=f.db.all(
                "SELECT * FROM instagram_posts WHERE page_id=? AND state!='posted' AND kind!='repost' ORDER BY scheduled",
                (page,),
            ),
        )
    if rid:
        reel = f.line.require(rid)
        data.update(
            job=row(f.db, rid),
            caption=caption(reel["plan"]),
            pages=[
                {"id": p["id"], "handle": p["handle"]}
                for p in f.pages.list()
                if connected(f, p["id"])
            ],
        )
    return data
