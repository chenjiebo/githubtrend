import os
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

LLM_API_KEY = os.getenv("LLM_API_KEY", "")
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://api.deepseek.com")
LLM_MODEL = os.getenv("LLM_MODEL", "deepseek-v4-flash")
LLM_PRICE_INPUT = float(os.getenv("LLM_PRICE_INPUT", "1.0"))
LLM_PRICE_OUTPUT = float(os.getenv("LLM_PRICE_OUTPUT", "2.0"))
FEISHU_WEBHOOK_URL = os.getenv("FEISHU_WEBHOOK_URL", "")
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN", "")
TOP_N = int(os.getenv("TOP_N", "10"))

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0.0.0 Safari/537.36"
)

llm_client = OpenAI(api_key=LLM_API_KEY, base_url=LLM_BASE_URL)

IS_DEEPSEEK = "deepseek" in LLM_BASE_URL.lower()
LLM_EXTRA_PARAMS = {"extra_body": {"thinking": {"type": "disabled"}}} if IS_DEEPSEEK else {}
