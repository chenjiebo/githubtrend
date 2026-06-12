"""Generic Feishu webhook sender, shared by all report modules."""

import json
import logging
import time
import requests
from app.config import FEISHU_WEBHOOK_URL

logger = logging.getLogger(__name__)

SEPARATOR = "━" * 28


def send_to_feishu(message: dict) -> bool:
    """Send a message to Feishu with retry on rate limit."""
    if not FEISHU_WEBHOOK_URL:
        logger.error("FEISHU_WEBHOOK_URL not configured")
        return False

    for attempt in range(3):
        resp = requests.post(
            FEISHU_WEBHOOK_URL,
            headers={"Content-Type": "application/json"},
            data=json.dumps(message),
            timeout=10,
        )

        if resp.status_code == 200:
            result = resp.json()
            code = result.get("code", result.get("StatusCode", -1))
            if code == 0:
                return True
            elif code == 11232:
                wait = (attempt + 1) * 10
                logger.warning("Feishu rate limited, retry in %ds...", wait)
                time.sleep(wait)
                continue
            else:
                logger.error("Feishu API error: %s", result)
                return False
        else:
            logger.error("Feishu HTTP error: %s %s", resp.status_code, resp.text)
            return False

    logger.error("Feishu send failed after 3 retries")
    return False
