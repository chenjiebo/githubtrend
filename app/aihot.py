"""Fetch AI HOT daily report, pick top 1 with LLM, build Feishu message."""

import logging
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from app.config import llm_client, LLM_MODEL, LLM_EXTRA_PARAMS, USER_AGENT
from app.feishu import SEPARATOR

logger = logging.getLogger(__name__)

AIHOT_API = "https://aihot.virxact.com/api/public/daily"

TOP_PICK_PROMPT = """以下是今天的 AI 行业动态列表。
请从中选出"今天最值得一个开发者花 5 分钟了解"的 1 条。

选择标准（按优先级）：
1. 技术突破性 > 实用性 > 热度
2. 偏好模型发布、开源项目、开发者工具方向
3. 避免选纯商业合作、融资新闻、观点类内容

用 1-2 句话说明推荐理由。

严格按照以下格式输出一行，左边是你选中条目的完整标题，右边是理由：
{条目标题}｜{你的推荐理由}

示例：
GPT-5 发布，推理能力大幅提升｜首次在数学推理上超越人类专家水平，对所有做 AI 应用的开发者都有直接影响。"""


def _make_session() -> requests.Session:
    session = requests.Session()
    retry = Retry(total=3, backoff_factor=5, status_forcelist=[502, 503, 504])
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    session.headers.update({"User-Agent": USER_AGENT})
    return session


session = _make_session()


def fetch_daily() -> dict | None:
    try:
        resp = session.get(AIHOT_API, timeout=30)
        if resp.status_code != 200:
            logger.error("AI HOT API error: %s", resp.status_code)
            return None
        return resp.json(strict=False)
    except Exception as e:
        logger.error("AI HOT fetch failed: %s", e)
        return None


def pick_top1(daily: dict) -> dict | None:
    items_text = []
    for section in daily.get("sections", []):
        label = section.get("label", "")
        for item in section.get("items", []):
            title = item.get("title", "")
            summary = item.get("summary", "")
            items_text.append(f"- [{label}] {title}: {summary}")

    if not items_text:
        return None

    try:
        response = llm_client.chat.completions.create(
            model=LLM_MODEL,
            messages=[
                {"role": "system", "content": TOP_PICK_PROMPT},
                {"role": "user", "content": "\n".join(items_text)},
            ],
            temperature=0.5,
            max_tokens=200,
            **LLM_EXTRA_PARAMS,
        )
        text = response.choices[0].message.content
        if not text:
            return None

        for line in text.strip().split("\n"):
            line = line.strip()
            if not line:
                continue
            parts = line.split("｜", 1)
            if len(parts) < 2:
                parts = line.split("|", 1)
            if len(parts) >= 2:
                pick_title = parts[0].strip()
                reason = parts[1].strip()
                source_url = ""
                for section in daily.get("sections", []):
                    for item in section.get("items", []):
                        item_title = item.get("title", "").strip()
                        if item_title == pick_title or pick_title in item_title or item_title in pick_title:
                            source_url = item.get("sourceUrl", "")
                            pick_title = item_title
                            break
                return {"title": pick_title, "reason": reason, "url": source_url}
    except Exception as e:
        logger.error("AI HOT top 1 pick failed: %s", e)

    return None


def build_aihot_message(daily: dict, top1: dict | None) -> dict:
    content = []
    date = daily.get("date", "")

    if top1:
        content.append([{"tag": "text", "text": f"{SEPARATOR}\n"}])
        content.append([{"tag": "text", "text": "🏆 今日最值得关注\n"}])
        content.append([{"tag": "text", "text": f"{SEPARATOR}\n"}])
        line = [{"tag": "text", "text": "\n"}]
        if top1.get("url"):
            line.append({"tag": "a", "text": top1["title"], "href": top1["url"]})
        else:
            line.append({"tag": "text", "text": top1["title"]})
        content.append(line)
        content.append([{"tag": "text", "text": f"👉 {top1['reason']}"}])
        content.append([{"tag": "text", "text": f"   🤖 by {LLM_MODEL}"}])

    lead = daily.get("lead")
    if lead:
        title = lead.get("title", "")
        paragraph = lead.get("leadParagraph", "")
        if title:
            content.append([{"tag": "text", "text": f"\n\n📌 {title}\n"}])
        if paragraph:
            content.append([{"tag": "text", "text": f"{paragraph}\n"}])

    for section in daily.get("sections", []):
        label = section.get("label", "")
        items = section.get("items", [])
        if not items:
            continue

        content.append([{"tag": "text", "text": f"\n{SEPARATOR}\n"}])
        content.append([{"tag": "text", "text": f"  {label} ({len(items)})\n"}])
        content.append([{"tag": "text", "text": f"{SEPARATOR}\n"}])

        for i, item in enumerate(items, 1):
            title = item.get("title", "")
            summary = item.get("summary", "")
            source_url = item.get("sourceUrl", "")
            source_name = item.get("sourceName", "")

            line = [{"tag": "text", "text": f"\n{i}. "}]
            if source_url:
                line.append({"tag": "a", "text": title, "href": source_url})
            else:
                line.append({"tag": "text", "text": title})
            content.append(line)

            if summary:
                content.append([{"tag": "text", "text": f"   {summary}"}])
            if source_name:
                content.append([{"tag": "text", "text": f"   📡 {source_name}"}])

    flashes = daily.get("flashes", [])
    if flashes:
        content.append([{"tag": "text", "text": f"\n{SEPARATOR}\n"}])
        content.append([{"tag": "text", "text": f"  ⚡ 快讯 ({len(flashes)})\n"}])
        content.append([{"tag": "text", "text": f"{SEPARATOR}\n"}])
        for item in flashes:
            title = item.get("title", "")
            source_url = item.get("sourceUrl", "")
            line = [{"tag": "text", "text": "\n· "}]
            if source_url:
                line.append({"tag": "a", "text": title, "href": source_url})
            else:
                line.append({"tag": "text", "text": title})
            content.append(line)

    return {
        "msg_type": "post",
        "content": {
            "post": {
                "zh_cn": {
                    "title": f"🤖 AI HOT 日报 ({date})",
                    "content": content,
                }
            }
        },
    }
