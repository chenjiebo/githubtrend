#!/bin/bash
printenv | grep -Ei '^(LLM_|FEISHU_|GITHUB_|TOP_N|https?_proxy|HTTPS?_PROXY|no_proxy|NO_PROXY)' >> /etc/environment
cron -f
