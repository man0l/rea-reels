"""Platform numbers from the downloaded metadata: reach, engagement rates, title shape, age."""
import datetime

NAME = "packaging"


def run(ctx):
    i = ctx["info"]
    v, lk, cm = i.get("view_count"), i.get("like_count"), i.get("comment_count")
    title = i.get("title") or ""
    age = None
    if i.get("upload_date"):
        d = datetime.datetime.strptime(i["upload_date"], "%Y%m%d").date()
        age = (datetime.date.today() - d).days
    return {
        "title": title,
        "title_words": len(title.split()),
        "title_is_question": title.strip().endswith("?"),
        "upload_date": i.get("upload_date"),
        "days_live": age,
        "views": v,
        "views_per_day": round(v / max(1, age)) if v and age is not None else None,
        "like_rate_pct": round(100.0 * lk / v, 2) if v and lk else None,
        "comment_rate_pct": round(100.0 * cm / v, 3) if v and cm else None,
        "channel": i.get("channel") or i.get("uploader"),
        "followers": i.get("channel_follower_count"),
        "views_per_follower": round(v / i["channel_follower_count"], 1) if v and i.get("channel_follower_count") else None,
    }
