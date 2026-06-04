import time
from app.scraper import scrape_all_trending, fetch_readmes
from app.analyzer import analyze_repos
from app.feishu import send_feishu


def main():
    print("=== GitHub Trending Tracker ===\n")
    start_time = time.time()

    print("[1/4] Scraping trending repos...")
    trending_data = scrape_all_trending()
    for period, repos in trending_data.items():
        print(f"  {period}: {len(repos)} repos")

    print("\n[2/4] Fetching READMEs...")
    readmes = fetch_readmes(trending_data)
    print(f"  Fetched {len(readmes)} READMEs")

    print("\n[3/4] Analyzing repos with DeepSeek...")
    analyses, top1, stats = analyze_repos(trending_data, readmes)
    print(f"  Analyzed {len(analyses)} repos")
    if top1:
        print(f"  Top 1: {top1['name']}")

    elapsed = time.time() - start_time
    print(f"\n  {stats.oneline(elapsed)}")

    print("\n[4/4] Sending to Feishu...")
    send_feishu(trending_data, analyses, top1, stats, elapsed)

    print("\nDone!")


if __name__ == "__main__":
    main()
