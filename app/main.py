import logging
import time
from app.trending import scrape_all_trending, fetch_readmes, analyze_repos, build_trending_message
from app.aihot import fetch_daily, pick_top1, build_aihot_message
from app.feishu import send_to_feishu

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)


def run_github_trending():
    logger.info("[GitHub Trending] Start")
    start_time = time.time()

    logger.info("[1/4] Scraping trending repos...")
    trending_data = scrape_all_trending()
    for period, repos in trending_data.items():
        logger.info("  %s: %d repos", period, len(repos))

    logger.info("[2/4] Fetching READMEs...")
    readmes = fetch_readmes(trending_data)
    logger.info("  Fetched %d READMEs", len(readmes))

    logger.info("[3/4] Analyzing repos with LLM...")
    analyses, top1, stats = analyze_repos(trending_data, readmes)
    logger.info("  Analyzed %d repos", len(analyses))
    if top1:
        logger.info("  Top 1: %s", top1['name'])

    elapsed = time.time() - start_time
    logger.info(stats.oneline(elapsed))

    logger.info("[4/4] Sending to Feishu...")
    message = build_trending_message(trending_data, analyses, top1, stats, elapsed)
    if send_to_feishu(message):
        logger.info("GitHub Trending message sent successfully!")


def run_aihot():
    logger.info("[AI HOT] Start")

    logger.info("[1/3] Fetching AI HOT daily report...")
    daily = fetch_daily()
    if not daily:
        return

    sections = daily.get("sections", [])
    total_items = sum(len(s.get("items", [])) for s in sections)
    logger.info("  %s, %d items across %d sections", daily.get("date"), total_items, len(sections))

    logger.info("[2/3] Picking top 1 with LLM...")
    top1 = pick_top1(daily)
    if top1:
        logger.info("  Top 1: %s", top1["title"])

    logger.info("[3/3] Sending to Feishu...")
    message = build_aihot_message(daily, top1)
    if send_to_feishu(message):
        logger.info("AI HOT message sent successfully!")


def main():
    logger.info("=== Daily Digest ===")

    try:
        run_github_trending()
    except Exception as e:
        logger.error("GitHub Trending failed, skipping: %s", e)

    time.sleep(3)

    try:
        run_aihot()
    except Exception as e:
        logger.error("AI HOT failed, skipping: %s", e)

    logger.info("Done!")


if __name__ == "__main__":
    main()
