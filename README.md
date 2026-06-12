# GitHub Trending + AI HOT 日报

每天自动推送两份日报到飞书群：

1. **GitHub Trending** — 抓取 Daily / Weekly / Monthly 三个维度的热门仓库，调用 LLM 分析领域、用途和亮点
2. **AI HOT 行业动态** — 接入 [AI HOT](https://aihot.virxact.com) API，获取每日 AI 行业精编资讯

两份日报独立运行，互不影响。均由 LLM 智能推荐「今日最值得关注」的 1 个条目。

技术栈：Python + BeautifulSoup + OpenAI SDK + Docker

## 功能

- 抓取 GitHub Trending 三个维度的热门仓库
- 获取每个仓库的 README，调用 LLM 生成中文分析（领域标签、简介、痛点、亮点）
- 自动识别 AI Skill / AI Harness 类项目并标注
- 接入 AI HOT API，获取 AI 模型发布、产品更新、行业动态、论文、技巧等资讯
- 两份日报各有 LLM 推荐的「今日最值得关注」
- 跨维度去重，重复仓库用引用展示
- 通过飞书 Webhook 推送富文本消息，附带 token 用量和费用统计
- 网络请求自动重试，飞书频率限制自动重试

## 项目结构

```
├── app/                  # 源码
│   ├── main.py           # 入口，编排两份日报
│   ├── trending.py       # GitHub Trending：抓取 + LLM 分析 + 消息构建
│   ├── aihot.py          # AI HOT：日报获取 + LLM 推荐 + 消息构建
│   ├── feishu.py         # 通用飞书 Webhook 发送（含限流重试）
│   └── config.py         # 配置（环境变量、LLM 客户端、User-Agent）
├── Dockerfile            # 应用镜像
├── Dockerfile.base       # 基础镜像（含 cron、tzdata），国内服务器拉不到官方镜像时可本地构建后传上去
├── docker-compose.yml
├── crontab               # 定时任务（每天 9:30 北京时间）
├── entrypoint.sh
├── requirements.txt
└── .env.example
```

## 快速开始

```bash
# 安装依赖
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 配置
cp .env.example .env
# 编辑 .env 填入 LLM_API_KEY 和 FEISHU_WEBHOOK_URL

# 运行
python -m app.main
```

## Docker 部署

```bash
# 构建并启动（每天 9:30 自动执行）
docker compose up -d --build

# 手动执行一次
docker compose exec app python -m app.main

# 查看日志
docker compose logs -f

# 历史日志也保留在容器内的文件里
docker compose exec app cat /var/log/github-trending.log
```

## 配置项

| 环境变量 | 必填 | 说明 |
|---------|------|------|
| `LLM_API_KEY` | ✅ | LLM API 密钥 |
| `LLM_BASE_URL` | ❌ | API 地址，默认 `https://api.deepseek.com` |
| `LLM_MODEL` | ❌ | 模型名称，默认 `deepseek-v4-flash` |
| `LLM_PRICE_INPUT` | ❌ | 输入价格（元/百万tokens），默认 1.0 |
| `LLM_PRICE_OUTPUT` | ❌ | 输出价格（元/百万tokens），默认 2.0 |
| `FEISHU_WEBHOOK_URL` | ✅ | 飞书自定义机器人 Webhook 地址 |
| `GITHUB_TOKEN` | ❌ | GitHub Token，提升 API 速率限制 |
| `TOP_N` | ❌ | 每个维度抓取的仓库数，默认 10 |

兼容所有 OpenAI 协议的模型，例如：

```bash
# DeepSeek（默认）
LLM_BASE_URL=https://api.deepseek.com
LLM_MODEL=deepseek-v4-flash

# OpenAI
LLM_BASE_URL=https://api.openai.com/v1
LLM_MODEL=gpt-4o-mini

# 本地 Ollama
LLM_BASE_URL=http://localhost:11434/v1
LLM_MODEL=qwen2.5
```
