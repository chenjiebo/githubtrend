FROM githubtrend-base:0.0.1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt -i http://mirrors.aliyun.com/pypi/simple/ --trusted-host=mirrors.aliyun.com

COPY app/ app/
COPY crontab /etc/cron.d/github-trending
RUN chmod 0644 /etc/cron.d/github-trending && crontab /etc/cron.d/github-trending

COPY entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

CMD ["/entrypoint.sh"]
