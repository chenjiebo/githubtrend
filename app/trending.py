"""GitHub Trending domain: scrape repos, analyze with LLM, build Feishu message."""

import base64
import logging
import time
from datetime import date
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from bs4 import BeautifulSoup
from app.config import (
    GITHUB_TOKEN,
    TOP_N,
    USER_AGENT,
    llm_client,
    LLM_MODEL,
    LLM_EXTRA_PARAMS,
    LLM_PRICE_INPUT,
    LLM_PRICE_OUTPUT,
)
from app.feishu import SEPARATOR

logger = logging.getLogger(__name__)

PERIODS = ["daily", "weekly", "monthly"]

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

SYSTEM_PROMPT = """你是一个技术分析专家。用户会给你一个 GitHub 仓库的名称、描述和 README。
请你站在一个开发者的角度，用通俗易懂的中文分析这个项目。

## 输出要求

1. **领域标签**：给出 2-4 个细粒度标签，用 / 分隔。
   不要用笼统的"AI/ML"或"开发工具"，要具体到子领域。
   示例：LLM推理优化 / Token压缩 / 上下文管理
   示例：容器安全扫描 / 漏洞检测 / SBOM分析 / K8s安全
   示例：浏览器自动化 / 反检测 / 爬虫基础设施
   如果项目本质上只是一个 AI Agent 的 Skill/Plugin（即给 Claude、ChatGPT 等 AI 助手用的技能包），
   领域标签里必须包含"AI Skill"，例如：AI Skill / 美食推荐 / 口味偏好
   如果项目是一个 AI Agent Harness（即让 AI 代理能持续运行、自主学习、管理记忆、协调多个能力的运行时框架），
   领域标签里必须包含"AI Harness"。判断依据是项目的实际功能，而不是名字。
   例如 hermes-agent 这类提供 agent 运行时、记忆管理、技能加载、多平台部署的项目就是 Harness；
   而一个叫 harness 但实际做的是 Claude Code 插件/技能生成的项目就不是 Harness。
   示例：AI Harness / Agent运行时 / 持续学习 / 记忆管理

2. **这是什么**：用 1-2 句大白话解释这个项目是什么东西，给不了解它的人也能听懂。
   不要用"该项目是一个..."这种套话开头，直接说它是什么、做什么。
   好的示例："一个浏览器插件，帮你屏蔽 AI 生成的低质量搜索结果，让 Google 搜索更干净。"
   差的示例："该项目解决了搜索引擎中AI内容泛滥的问题。"

3. **解决什么问题**：用 1-2 句话说清楚，没有这个工具之前，开发者/用户面临什么痛点？这个工具怎么解决的？

4. **亮点**：用 1 句话说明它最突出的特点或为什么火。

严格按照以下格式输出，每个字段独占一行，不要添加多余内容：
领域：xxx / xxx / xxx
简介：xxx
痛点：xxx
亮点：xxx"""

TOP_PICK_PROMPT = """以下是今天 GitHub Trending 上的热门仓库及其分析摘要。
每个仓库后面标注了它出现在哪些榜单（daily/weekly/monthly）。
请从中选出"今天最值得一个开发者花 10 分钟了解"的 1 个项目。

选择标准（按优先级）：
1. 优先选近期新冒出来的项目（只在 daily 出现、不在 monthly 的大概率是新项目），避免推荐已经连续多天霸榜的老面孔
2. 技术创新性 > 实用性 > 热度
3. 偏好 AI/LLM 应用、后端基础设施方向，但如果其他领域的项目足够突破性也可以选
4. 任何类型的项目都可以入选，包括 AI Skill、Harness、工具库等

用 2-3 句话说明推荐理由，说清楚为什么这个项目值得花时间了解。不要重复之前的分析，要有新的见解。

严格按照以下格式输出，不要多余内容：
owner/repo｜推荐理由"""


# ---------- Scraping ----------

def _make_session() -> requests.Session:
    """Create a session with retry and longer timeout for China network."""
    session = requests.Session()
    retry = Retry(total=3, backoff_factor=5, status_forcelist=[502, 503, 504])
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    session.headers.update({"User-Agent": USER_AGENT})
    return session


session = _make_session()


def scrape_trending(period: str) -> list[dict]:
    url = f"https://github.com/trending?since={period}"
    resp = session.get(url, timeout=60)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")

    repos = []
    for article in soup.find_all("article", class_="Box-row"):
        h2 = article.find("h2")
        if not h2:
            continue
        a_tag = h2.find("a")
        if not a_tag:
            continue

        full_name = a_tag["href"].strip().lstrip("/")

        desc_p = article.find("p")
        description = desc_p.text.strip() if desc_p else ""

        lang_span = article.find("span", attrs={"itemprop": "programmingLanguage"})
        language = lang_span.text.strip() if lang_span else ""

        muted_links = article.find_all("a", class_="Link--muted")
        stars = muted_links[0].text.strip() if len(muted_links) > 0 else ""
        forks = muted_links[1].text.strip() if len(muted_links) > 1 else ""

        period_span = article.find("span", class_="d-inline-block float-sm-right")
        period_stars = period_span.text.strip() if period_span else ""

        repos.append({
            "full_name": full_name,
            "description": description,
            "language": language,
            "stars": stars,
            "forks": forks,
            "period_stars": period_stars,
            "url": f"https://github.com/{full_name}",
        })
        if len(repos) >= TOP_N:
            break

    return repos


def fetch_readme(full_name: str) -> str:
    for filename in ["README.md", "readme.md", "README.rst", "README"]:
        raw_url = f"https://raw.githubusercontent.com/{full_name}/HEAD/{filename}"
        try:
            resp = session.get(raw_url, timeout=60)
            if resp.status_code == 200 and resp.text.strip():
                content = resp.text
                if len(content) > 60000:
                    content = content[:60000]
                return content
        except Exception:
            continue

    api_url = f"https://api.github.com/repos/{full_name}/readme"
    api_headers = {"Accept": "application/vnd.github.v3+json"}
    if GITHUB_TOKEN:
        api_headers["Authorization"] = f"token {GITHUB_TOKEN}"
    try:
        resp = session.get(api_url, headers=api_headers, timeout=60)
        if resp.status_code != 200:
            return ""
        data = resp.json()
        content = base64.b64decode(data["content"]).decode("utf-8", errors="replace")
        if len(content) > 60000:
            content = content[:60000]
        return content
    except Exception:
        return ""


def scrape_all_trending() -> dict[str, list[dict]]:
    result = {}
    for period in PERIODS:
        logger.info("Scraping %s trending...", period)
        result[period] = scrape_trending(period)
        time.sleep(1)
    return result


def fetch_readmes(trending_data: dict[str, list[dict]]) -> dict[str, str]:
    seen = set()
    readmes = {}
    for period in PERIODS:
        for repo in trending_data[period]:
            name = repo["full_name"]
            if name in seen:
                continue
            seen.add(name)
            logger.info("  Fetching README: %s", name)
            readmes[name] = fetch_readme(name)
            time.sleep(0.5)
    return readmes


# ---------- LLM analysis ----------

class TokenStats:
    def __init__(self):
        self.input_tokens = 0
        self.output_tokens = 0

    def add(self, usage):
        self.input_tokens += usage.prompt_tokens
        self.output_tokens += usage.completion_tokens

    @property
    def total_tokens(self):
        return self.input_tokens + self.output_tokens

    @property
    def cost_yuan(self):
        return (self.input_tokens * LLM_PRICE_INPUT + self.output_tokens * LLM_PRICE_OUTPUT) / 1_000_000

    def oneline(self, elapsed: float) -> str:
        minutes = int(elapsed // 60)
        seconds = int(elapsed % 60)
        time_str = f"{minutes}m{seconds}s" if minutes > 0 else f"{seconds}s"
        return (
            f"⏱{time_str} | "
            f"📥{self.input_tokens:,} 📤{self.output_tokens:,} "
            f"(共{self.total_tokens:,} tokens) | "
            f"💰¥{self.cost_yuan:.4f}"
        )


def analyze_repo(full_name: str, description: str, readme: str, stats: TokenStats) -> dict:
    user_content = f"仓库：{full_name}\n描述：{description}\n\nREADME 内容：\n{readme}"

    try:
        response = llm_client.chat.completions.create(
            model=LLM_MODEL,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_content},
            ],
            temperature=0.3,
            max_tokens=500,
            **LLM_EXTRA_PARAMS,
        )
        if response.usage:
            stats.add(response.usage)
        text = response.choices[0].message.content
        if not text:
            return {"domain": "未知", "summary": description or "未知", "problem": "", "highlight": ""}
        return parse_analysis(text.strip())
    except Exception as e:
        logger.error("Analysis failed for %s: %s", full_name, e)
        return {"domain": "未知", "summary": description or "未知", "problem": "", "highlight": ""}


def parse_analysis(text: str) -> dict:
    result = {"domain": "", "summary": "", "problem": "", "highlight": ""}
    field_map = {
        "领域": "domain",
        "简介": "summary",
        "痛点": "problem",
        "亮点": "highlight",
    }
    for line in text.split("\n"):
        line = line.strip()
        for prefix, key in field_map.items():
            if line.startswith(f"{prefix}："):
                result[key] = line[len(prefix) + 1:].strip()
                break
            elif line.startswith(f"{prefix}:"):
                result[key] = line[len(prefix) + 1:].strip()
                break
    return result


def pick_top1(trending_data: dict, analyses: dict, stats: TokenStats) -> dict | None:
    repo_periods = {}
    for period in PERIODS:
        for repo in trending_data[period]:
            repo_periods.setdefault(repo["full_name"], []).append(period)

    summaries = []
    seen = set()
    for period in PERIODS:
        for repo in trending_data[period]:
            name = repo["full_name"]
            if name in seen:
                continue
            seen.add(name)
            a = analyses.get(name, {})
            appears = "+".join(repo_periods[name])
            summaries.append(
                f"- {name} [{appears}]: {a.get('summary', '')} [{a.get('domain', '')}] "
                f"⭐{repo['stars']} {repo['period_stars']}"
            )

    user_content = "\n".join(summaries)
    try:
        response = llm_client.chat.completions.create(
            model=LLM_MODEL,
            messages=[
                {"role": "system", "content": TOP_PICK_PROMPT},
                {"role": "user", "content": user_content},
            ],
            temperature=0.5,
            max_tokens=300,
            **LLM_EXTRA_PARAMS,
        )
        if response.usage:
            stats.add(response.usage)
        text = response.choices[0].message.content
        if not text:
            return None
        return parse_top1(text.strip())
    except Exception as e:
        logger.error("Top 1 pick failed: %s", e)
        return None


def parse_top1(text: str) -> dict | None:
    for line in text.strip().split("\n"):
        line = line.strip()
        if not line:
            continue
        line = line.lstrip("0123456789.、) ").strip()
        parts = line.split("｜", 1)
        if len(parts) < 2:
            parts = line.split("|", 1)
        if len(parts) < 2:
            continue
        return {"name": parts[0].strip(), "reason": parts[1].strip()}
    return None


def analyze_repos(trending_data: dict, readmes: dict) -> tuple[dict[str, dict], dict | None, TokenStats]:
    analyses = {}
    stats = TokenStats()
    seen = set()
    for period in PERIODS:
        for repo in trending_data[period]:
            name = repo["full_name"]
            if name in seen:
                continue
            seen.add(name)
            logger.info("Analyzing: %s", name)
            readme = readmes.get(name, "")
            analyses[name] = analyze_repo(name, repo["description"], readme, stats)
            time.sleep(0.5)

    logger.info("Picking top 1...")
    top1 = pick_top1(trending_data, analyses, stats)

    return analyses, top1, stats


# ---------- Feishu message ----------

def build_trending_message(trending_data: dict, analyses: dict, top1: dict | None, stats=None, elapsed: float = 0) -> dict:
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
        content.append([{"tag": "text", "text": f"   🤖 by {LLM_MODEL}"}])

    first_seen = {}
    for period in PERIODS:
        for i, repo in enumerate(trending_data[period], 1):
            name = repo["full_name"]
            if name not in first_seen:
                first_seen[name] = (period, i)

    for period in PERIODS:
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
                    "title": f"🔥 GitHub Trending 日报 ({date.today().isoformat()})",
                    "content": content,
                }
            }
        },
    }
