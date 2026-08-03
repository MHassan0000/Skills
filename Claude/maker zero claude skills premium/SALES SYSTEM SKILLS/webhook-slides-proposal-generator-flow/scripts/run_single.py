"""run_single.py — generate one proposal by Monday pulse ID.

Usage:
  python3 scripts/run_single.py --pulse-id 1234567890
"""
import argparse, sys, os, json

sys.path.insert(0, os.path.dirname(__file__))
from proposal_core import run_for_pulse
from io_store import write_rows


def main():
    parser = argparse.ArgumentParser(description="Generate a single proposal from a Monday item")
    parser.add_argument("--pulse-id", required=True, type=int, help="Monday item pulse ID")
    args = parser.parse_args()

    print(f"Fetching Monday item {args.pulse_id} ...")
    result = run_for_pulse(args.pulse_id)
    print(f"Done. Share link: {result['share_link']}")

    # Log to output CSV
    write_rows([result], "data/output.csv")
    print(f"Result written to data/output.csv")


if __name__ == "__main__":
    main()
