import json
import requests
from app.config import FEISHU_WEBHOOK_URL

PERIOD_NAMES = {
    "daily": "📅 今日热门 (Daily)",
    "weekly": "📆 本周热门 (Weekly)",
    "monthly": "🗓️ 本月热门 (Monthly)",
}

PERIOD_SHORT = {
    "daily": "今日",
    "weekly": "本周",
    "monthly": "本月",
}

SEPARATOR = "━" * 28


def build_message(trending_data: dict, analyses: dict, top1: dict | None, stats=None, elapsed: float = 0) -> dict:
    content = []

    if stats:
        content.append([{"tag": "text", "text": stats.oneline(elapsed)}])

    if top1:
        name = top1["name"]
        reason = top1["reason"]
        url = f"https://github.com/{name}"
        content.append([{"tag": "text", "text": f"\n\n{SEPARATOR}\n"}])
        content.append([{"tag": "text", "text": "🏆 今日最值得关注\n"}])
        content.append([{"tag": "text", "text": f"{SEPARATOR}\n"}])
        content.append([
            {"tag": "text", "text": "\n"},
            {"tag": "a", "text": name, "href": url},
        ])
        content.append([{"tag": "text", "text": f"👉 {reason}"}])

    first_seen = {}
    for period in ["daily", "weekly", "monthly"]:
        for i, repo in enumerate(trending_data[period], 1):
            name = repo["full_name"]
            if name not in first_seen:
                first_seen[name] = (period, i)

    for period in ["daily", "weekly", "monthly"]:
        repos = trending_data[period]
        if not repos:
            continue

        section_title = PERIOD_NAMES[period]
        content.append([{"tag": "text", "text": f"\n\n{SEPARATOR}\n"}])
        content.append([{"tag": "text", "text": f"  {section_title}\n"}])
        content.append([{"tag": "text", "text": f"{SEPARATOR}\n"}])

        for i, repo in enumerate(repos, 1):
            name = repo["full_name"]
            origin_period, origin_idx = first_seen[name]

            lang = f" | {repo['language']}" if repo["language"] else ""
            stars = f" | ⭐ {repo['stars']}" if repo["stars"] else ""
            period_stars = f" | {repo['period_stars']}" if repo["period_stars"] else ""

            line = []
            line.append({"tag": "text", "text": f"\n{i}. "})
            line.append({"tag": "a", "text": name, "href": repo["url"]})
            line.append({"tag": "text", "text": f"{lang}{stars}{period_stars}"})
            content.append(line)

            if origin_period != period:
                ref_label = PERIOD_SHORT[origin_period]
                content.append([{"tag": "text", "text": f"   👆 见{ref_label}热门 #{origin_idx}"}])
                continue

            analysis = analyses.get(name, {})
            domain = analysis.get("domain", "")
            summary = analysis.get("summary", "")
            problem = analysis.get("problem", "")
            highlight = analysis.get("highlight", "")

            if domain:
                content.append([{"tag": "text", "text": f"   🏷️ {domain}"}])
            if summary:
                content.append([{"tag": "text", "text": f"   📖 {summary}"}])
            if problem:
                content.append([{"tag": "text", "text": f"   💡 {problem}"}])
            if highlight:
                content.append([{"tag": "text", "text": f"   🔥 {highlight}"}])

    return {
        "msg_type": "post",
        "content": {
            "post": {
                "zh_cn": {
                    "title": "🔥 GitHub Trending 日报",
                    "content": content,
                }
            }
        },
    }


def send_feishu(trending_data: dict, analyses: dict, top1: dict | None, stats=None, elapsed: float = 0):
    if not FEISHU_WEBHOOK_URL:
        print("ERROR: FEISHU_WEBHOOK_URL not configured")
        return False

    message = build_message(trending_data, analyses, top1, stats, elapsed)
    resp = requests.post(
        FEISHU_WEBHOOK_URL,
        headers={"Content-Type": "application/json"},
        data=json.dumps(message),
        timeout=10,
    )

    if resp.status_code == 200:
        result = resp.json()
        if result.get("code") == 0 or result.get("StatusCode") == 0:
            print("Feishu message sent successfully!")
            return True
        else:
            print(f"Feishu API error: {result}")
            return False
    else:
        print(f"Feishu HTTP error: {resp.status_code} {resp.text}")
        return False
