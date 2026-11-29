import argparse
import os
import sys

from app.services.ingest_service import export_news_to_json_from_db


def main() -> None:
    parser = argparse.ArgumentParser(description="Export ingested news from database to static JSON.")
    parser.add_argument("--days", type=int, default=7, help="Only export items ingested in recent N days")
    parser.add_argument("--limit", type=int, default=500, help="Max items to export")
    parser.add_argument("--output-dir", default="", help="Override STATIC_NEWS_OUTPUT_DIR")
    args = parser.parse_args()

    if args.output_dir:
        os.environ["STATIC_NEWS_OUTPUT_DIR"] = args.output_dir

    try:
        result = export_news_to_json_from_db(days=args.days, limit=args.limit)
    except Exception as e:
        print(f"[export_news_to_json] failed: {e}", file=sys.stderr)
        sys.exit(1)

    print(f"[export_news_to_json] exported={result['exported_count']} dir={result['output_dir']}")


if __name__ == "__main__":
    main()
