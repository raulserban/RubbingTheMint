"""Publish scheduled single-image posts to Instagram (Rubbing the Mint | Romanisme).

Runs in GitHub Actions. Reads schedule.json (id, date, time, image, caption), posts the
oldest item that is due (date + time, Europe/Bucharest) and not yet posted, and records it
in posted.json. An item may be posted LATE, never EARLY.

Environment:
  IG_TOKEN      access token (GitHub secret)
  IG_USER_ID    Instagram professional account ID
  POST_ID       optional: publish this item id (e.g. E05 or A12) instead of the due one
  DRY_RUN       "true" = create the media container but do NOT publish
"""
import datetime
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

GRAPH = "https://graph.facebook.com/v27.0"
REPO_RAW = "https://raw.githubusercontent.com/raulserban/RubbingTheMint/main"
HERE = os.path.dirname(os.path.abspath(__file__))

TOKEN = os.environ["IG_TOKEN"].strip()
IG_USER_ID = os.environ.get("IG_USER_ID", "17841458980833281").strip()
DRY_RUN = os.environ.get("DRY_RUN", "false").lower() == "true"
POST_ID = os.environ.get("POST_ID", "").strip().upper()
TZ = ZoneInfo("Europe/Bucharest")


def log(msg):
    print(str(msg).replace(TOKEN, "***"), flush=True)


def api(method, path, params=None, attempts=4):
    params = dict(params or {})
    params["access_token"] = TOKEN
    data = urllib.parse.urlencode(params)
    url = f"{GRAPH}/{path}"
    for i in range(1, attempts + 1):
        try:
            if method == "GET":
                req = urllib.request.Request(f"{url}?{data}")
            else:
                req = urllib.request.Request(url, data=data.encode(), method="POST")
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            body = e.read().decode(errors="replace")
            log(f"HTTP {e.code} on {method} {path} (attempt {i}): {body}")
            if e.code < 500 and e.code != 429:
                raise SystemExit(f"Instagram API error: {body}".replace(TOKEN, "***"))
        except (urllib.error.URLError, TimeoutError) as e:
            log(f"Network error on {method} {path} (attempt {i}): {e}")
        time.sleep(10 * i)
    raise SystemExit(f"Giving up on {method} {path}")


def wait_finished(container_id, label):
    for _ in range(30):
        st = api("GET", container_id, {"fields": "status_code"}).get("status_code")
        if st == "FINISHED":
            return
        if st in ("ERROR", "EXPIRED"):
            raise SystemExit(f"{label}: container status {st}")
        time.sleep(5)
    raise SystemExit(f"{label}: container not ready in time")


def due_at(s):
    d = datetime.date.fromisoformat(s["date"])
    hh, mm = map(int, s["time"].split(":"))
    return datetime.datetime(d.year, d.month, d.day, hh, mm, tzinfo=TZ)


def pick(schedule, posted, now):
    """Return the item to post now, or None."""
    if POST_ID:
        item = next((s for s in schedule if s["id"] == POST_ID), None)
        if not item:
            raise SystemExit(f"Post {POST_ID} not in schedule")
        return item
    due = [s for s in schedule if due_at(s) <= now and s["id"] not in posted]
    if not due:
        nxt = next((s for s in sorted(schedule, key=due_at) if due_at(s) > now), None)
        log(f"Nothing due now ({now:%Y-%m-%d %H:%M} Bucharest). Next: "
            + (f"{nxt['id']} at {due_at(nxt):%Y-%m-%d %H:%M}" if nxt else "none"))
        return None
    item = min(due, key=due_at)
    last = max((v.get("timestamp") or "" for v in posted.values()), default="")
    if last:
        last_dt = datetime.datetime.strptime(last, "%Y-%m-%dT%H:%M:%S%z")
        if now - last_dt < datetime.timedelta(minutes=90):
            log(f"{item['id']} is due, but the last post was at {last_dt.astimezone(TZ):%Y-%m-%d %H:%M}. "
                "Waiting (min. 90 min between posts).")
            return None
    late = now - due_at(item)
    log(f"{item['id']} was due at {due_at(item):%Y-%m-%d %H:%M} ({int(late.total_seconds() // 60)} min late).")
    return item


def main():
    schedule = json.load(open(os.path.join(HERE, "schedule.json")))
    posted_path = os.path.join(HERE, "posted.json")
    posted = json.load(open(posted_path)) if os.path.exists(posted_path) else {}

    item = pick(schedule, posted, datetime.datetime.now(TZ))
    if not item:
        return
    pid = item["id"]
    if pid in posted and not DRY_RUN:
        log(f"{pid} already posted: {posted[pid].get('permalink')}. Skipping.")
        return

    log(f"{pid} - {item['title']} | dry_run={DRY_RUN}")
    recent = api("GET", f"{IG_USER_ID}/media", {"fields": "caption,permalink", "limit": "5"})
    for m in recent.get("data", []):
        if (m.get("caption") or "").strip() == item["caption"].strip() and not DRY_RUN:
            log(f"{pid} already on Instagram: {m.get('permalink')}. Skipping.")
            return

    url = f"{REPO_RAW}/{urllib.parse.quote(item['image'])}"
    c = api("POST", f"{IG_USER_ID}/media", {"image_url": url, "caption": item["caption"]})
    log(f"  container {c['id']}")
    wait_finished(c["id"], pid)

    if DRY_RUN:
        log("DRY RUN OK - everything is ready, nothing was published.")
        return

    media = api("POST", f"{IG_USER_ID}/media_publish", {"creation_id": c["id"]})
    info = api("GET", media["id"], {"fields": "permalink,timestamp"})
    log(f"PUBLISHED {pid}: {info.get('permalink')}")
    posted[pid] = {"title": item["title"], "media_id": media["id"],
                   "permalink": info.get("permalink"), "timestamp": info.get("timestamp")}
    with open(posted_path, "w") as f:
        json.dump(posted, f, indent=2, ensure_ascii=False)


if __name__ == "__main__":
    main()
