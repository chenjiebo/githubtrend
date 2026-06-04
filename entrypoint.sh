#!/bin/bash
printenv | grep -E '^(LLM_|FEISHU_|GITHUB_|TOP_N)' >> /etc/environment
cron -f
