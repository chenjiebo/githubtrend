import base64
import time
import requests
from bs4 import BeautifulSoup
from app.config import GITHUB_TOKEN, TOP_N

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/120.0.0.0 Safari/537.36",
}

PERIODS = ["daily", "weekly", "monthly"]


def scrape_trending(period: str) -> list[dict]:
    url = f"https://github.com/trending?since={period}"
    resp = requests.get(url, headers=HEADERS, timeout=30)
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
            resp = requests.get(raw_url, headers=HEADERS, timeout=30)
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
        resp = requests.get(api_url, headers=api_headers, timeout=30)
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
        print(f"Scraping {period} trending...")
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
            print(f"  Fetching README: {name}")
            readmes[name] = fetch_readme(name)
            time.sleep(0.5)
    return readmes
