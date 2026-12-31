"""Command-line entry point for collection."""

from __future__ import annotations

import argparse
import logging

from internindia.collector import load_config, run_collection
from internindia.sources import fetch_json


def main() -> None:
    parser = argparse.ArgumentParser(prog="internindia")
    subparsers = parser.add_subparsers(dest="command", required=True)
    collect_parser = subparsers.add_parser(
        "collect", help="collect configured public job feeds"
    )
    mode = collect_parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--write", action="store_true", help="explicitly allow database writes"
    )
    mode.add_argument(
        "--dry-run", action="store_true", help="fetch postings without database writes"
    )
    arguments = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")

    config = load_config()
    dry_run = True if arguments.dry_run else False if arguments.write else None
    summary = run_collection(config, dry_run=dry_run, fetch=fetch_json)
    print("Collection summary:", ", ".join(f"{key}={value}" for key, value in summary.items()))


if __name__ == "__main__":
    main()
