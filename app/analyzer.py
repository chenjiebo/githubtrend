import os
import time
from openai import OpenAI
from app.config import LLM_API_KEY, LLM_BASE_URL, LLM_MODEL

client = OpenAI(api_key=LLM_API_KEY, base_url=LLM_BASE_URL)

PRICE_INPUT = float(os.getenv("LLM_PRICE_INPUT", "1.0"))   # 元/百万tokens
PRICE_OUTPUT = float(os.getenv("LLM_PRICE_OUTPUT", "2.0"))  # 元/百万tokens

# DeepSeek 模型默认开启思考模式，需要显式关闭；其他模型不需要
IS_DEEPSEEK = "deepseek" in LLM_BASE_URL.lower()
EXTRA_PARAMS = {"extra_body": {"thinking": {"type": "disabled"}}} if IS_DEEPSEEK else {}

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
        return (self.input_tokens * PRICE_INPUT + self.output_tokens * PRICE_OUTPUT) / 1_000_000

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
        response = client.chat.completions.create(
            model=LLM_MODEL,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_content},
            ],
            temperature=0.3,
            max_tokens=500,
            **EXTRA_PARAMS,
        )
        if response.usage:
            stats.add(response.usage)
        text = response.choices[0].message.content
        if not text:
            return {"domain": "未知", "summary": description or "未知", "problem": "", "highlight": ""}
        return parse_analysis(text.strip())
    except Exception as e:
        print(f"  Analysis failed for {full_name}: {e}")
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
    for period in ["daily", "weekly", "monthly"]:
        for repo in trending_data[period]:
            repo_periods.setdefault(repo["full_name"], []).append(period)

    summaries = []
    seen = set()
    for period in ["daily", "weekly", "monthly"]:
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
        response = client.chat.completions.create(
            model=LLM_MODEL,
            messages=[
                {"role": "system", "content": TOP_PICK_PROMPT},
                {"role": "user", "content": user_content},
            ],
            temperature=0.5,
            max_tokens=300,
            **EXTRA_PARAMS,
        )
        if response.usage:
            stats.add(response.usage)
        text = response.choices[0].message.content
        if not text:
            return None
        return parse_top1(text.strip())
    except Exception as e:
        print(f"  Top 1 pick failed: {e}")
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


def analyze_repos(trending_data: dict, readmes: dict) -> tuple[dict[str, dict], list[dict], TokenStats]:
    analyses = {}
    stats = TokenStats()
    seen = set()
    for period in ["daily", "weekly", "monthly"]:
        for repo in trending_data[period]:
            name = repo["full_name"]
            if name in seen:
                continue
            seen.add(name)
            print(f"  Analyzing: {name}")
            readme = readmes.get(name, "")
            analyses[name] = analyze_repo(name, repo["description"], readme, stats)
            time.sleep(0.5)

    print("  Picking top 1...")
    top1 = pick_top1(trending_data, analyses, stats)

    return analyses, top1, stats
