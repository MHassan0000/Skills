#!/usr/bin/env python3
"""
Standalone PhantomBuster agent launcher.
Run this after reviewing data/output.csv if you skipped --launch-phantom during run.py.
"""
import os
import requests
from dotenv import load_dotenv

load_dotenv()

PHANTOMBUSTER_API_KEY = os.environ.get("PHANTOMBUSTER_API_KEY", "")
PHANTOMBUSTER_AGENT_ID = os.environ.get("PHANTOMBUSTER_AGENT_ID", "")


def main():
    if not PHANTOMBUSTER_API_KEY:
        raise RuntimeError("PHANTOMBUSTER_API_KEY not set in environment")
    if not PHANTOMBUSTER_AGENT_ID:
        raise RuntimeError("PHANTOMBUSTER_AGENT_ID not set in environment")

    print(f"Launching PhantomBuster agent {PHANTOMBUSTER_AGENT_ID}...")
    resp = requests.post(
        "https://api.phantombuster.com/api/v2/agents/launch",
        headers={"X-Phantombuster-Key": PHANTOMBUSTER_API_KEY},
        json={"id": PHANTOMBUSTER_AGENT_ID},
        timeout=30,
    )
    resp.raise_for_status()
    print(f"Done: {resp.json()}")


if __name__ == "__main__":
    main()
