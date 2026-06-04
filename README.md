# GitHub Trending Tracker

每天自动抓取 GitHub Trending 仓库（Daily / Weekly / Monthly），调用 LLM（兼容 OpenAI 协议）分析每个仓库的领域、用途和亮点，并推送到飞书群。

技术栈：Python + BeautifulSoup + OpenAI SDK + Docker

## 功能

- 抓取 GitHub Trending 三个维度的热门仓库
- 获取每个仓库的 README，调用 LLM 生成中文分析（领域标签、简介、痛点、亮点）
- 自动识别 AI Skill / AI Harness 类项目并标注
- 智能推荐「今日最值得关注」的 1 个项目
- 跨维度去重，重复仓库用引用展示
- 通过飞书 Webhook 推送富文本消息，附带 token 用量和费用统计

## 项目结构

```
├── app/                  # 源码
│   ├── main.py           # 入口
│   ├── scraper.py        # 抓取 GitHub Trending + README
│   ├── analyzer.py       # LLM 分析 + TOP1 推荐
│   ├── feishu.py         # 飞书推送
│   └── config.py         # 配置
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
