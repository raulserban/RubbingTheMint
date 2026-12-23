"""Publish the daily Instagram Story (Rubbing the Mint | Romanisme).

Each morning the story shows the memory (amintire) that was posted the evening before.
Reads stories_schedule.json (id, source, date, time, image), posts the oldest story that
is due and not yet posted, and records it in posted_stories.json.
Separate from publish.py on purpose: stories do not count toward the 90-minute spacing of
feed posts, and a failing story can never block a feed post (and vice versa).

Environment: IG_TOKEN, IG_USER_ID, STORY_ID (optional, e.g. S24), DRY_RUN ("true" = no publish)
"""
import datetime
import json
import os
import urllib.parse

from publish import HERE, IG_USER_ID, DRY_RUN, REPO_RAW, TZ, api, due_at, log, wait_finished

STORY_ID = os.environ.get("STORY_ID", "").strip().upper()
MAX_LATE = datetime.timedelta(hours=18)  # a story older than this would show yesterday's news


def main():
    schedule = json.load(open(os.path.join(HERE, "stories_schedule.json")))
    path = os.path.join(HERE, "posted_stories.json")
    posted = json.load(open(path)) if os.path.exists(path) else {}
    now = datetime.datetime.now(TZ)

    if STORY_ID:
        item = next((s for s in schedule if s["id"] == STORY_ID), None)
        if not item:
            raise SystemExit(f"Story {STORY_ID} not in schedule")
    else:
        due = [s for s in schedule if due_at(s) <= now and s["id"] not in posted
               and now - due_at(s) <= MAX_LATE]
        if not due:
            nxt = next((s for s in sorted(schedule, key=due_at) if due_at(s) > now), None)
            log(f"No story due now ({now:%Y-%m-%d %H:%M} Bucharest). Next: "
                + (f"{nxt['id']} at {due_at(nxt):%Y-%m-%d %H:%M}" if nxt else "none"))
            return
        item = min(due, key=due_at)

    sid = item["id"]
    if sid in posted and not DRY_RUN:
        log(f"Story {sid} already posted. Skipping.")
        return
    log(f"Story {sid} (from {item['source']}: {item['title']}) | dry_run={DRY_RUN}")

    url = f"{REPO_RAW}/{urllib.parse.quote(item['image'])}"
    c = api("POST", f"{IG_USER_ID}/media", {"image_url": url, "media_type": "STORIES"})
    log(f"  container {c['id']}")
    wait_finished(c["id"], sid)
    if DRY_RUN:
        log("DRY RUN OK - story container ready, nothing was published.")
        return

    media = api("POST", f"{IG_USER_ID}/media_publish", {"creation_id": c["id"]})
    try:
        info = api("GET", media["id"], {"fields": "permalink,timestamp"})
    except SystemExit:
        info = {}
    log(f"PUBLISHED story {sid}: {info.get('permalink') or media['id']}")
    posted[sid] = {"title": item["title"], "source": item["source"], "media_id": media["id"],
                   "permalink": info.get("permalink"),
                   "timestamp": info.get("timestamp") or now.isoformat()}
    with open(path, "w") as f:
        json.dump(posted, f, indent=2, ensure_ascii=False)


if __name__ == "__main__":
    main()
