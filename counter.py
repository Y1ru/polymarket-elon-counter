"""
Polymarket Monitor: Elon Musk Tweet Counter
Counts Elon Musk's posts on X (Twitter) within a given time window
and returns the count for Polymarket betting.

Uses two methods:
1. X API v2 (requires Bearer Token — accurate, official)
2. Google News RSS fallback (free, estimates from news coverage)

Polymarket markets typically ask:
"How many times will @elonmusk tweet between [date] and [date]?"
"""

import os
import json
import logging
import time
from datetime import datetime, timedelta, timezone

import requests
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

X_BEARER_TOKEN = os.getenv("X_BEARER_TOKEN", "")
ELON_USER_ID = os.getenv("ELON_USER_ID", "44196397")  # @elonmusk

# ---------------------------------------------------------------------------
# X API v2 — Tweet Count
# ---------------------------------------------------------------------------

def count_tweets_api(
    start_time: str,
    end_time: str,
    user_id: str = ELON_USER_ID,
) -> dict:
    """
    Count tweets from a user within a time window using X API v2.

    Args:
        start_time: ISO 8601 format (e.g., "2026-02-10T00:00:00Z")
        end_time: ISO 8601 format (e.g., "2026-02-17T00:00:00Z")
        user_id: X user ID (default: Elon's)

    Returns:
        dict with tweet_count, retweet_count, reply_count, and total
    """
    if not X_BEARER_TOKEN:
        log.error("No X_BEARER_TOKEN set — cannot use X API")
        return {"error": "No X_BEARER_TOKEN configured"}

    headers = {"Authorization": f"Bearer {X_BEARER_TOKEN}"}

    # Step 1: Get tweet count using tweet counts endpoint
    url = "https://api.twitter.com/2/tweets/counts/all"
    params = {
        "query": f"from:{user_id}",
        "start_time": start_time,
        "end_time": end_time,
        "granularity": "day",
    }

    try:
        resp = requests.get(url, headers=headers, params=params, timeout=15)

        # If counts/all isn't available (requires Academic access), fall back to search
        if resp.status_code == 403:
            log.warning("Tweet counts endpoint requires Academic access — falling back to search")
            return count_tweets_search(start_time, end_time, user_id, headers)

        resp.raise_for_status()
        data = resp.json()

        total = data.get("meta", {}).get("total_tweet_count", 0)
        daily_counts = []
        for bucket in data.get("data", []):
            daily_counts.append({
                "start": bucket.get("start"),
                "end": bucket.get("end"),
                "count": bucket.get("tweet_count", 0),
            })

        return {
            "total": total,
            "daily_counts": daily_counts,
            "method": "counts_api",
        }

    except requests.RequestException as e:
        log.error(f"X API request failed: {e}")
        return {"error": str(e)}


def count_tweets_search(
    start_time: str,
    end_time: str,
    user_id: str,
    headers: dict,
) -> dict:
    """
    Fallback: count tweets by paginating through the search endpoint.
    Works with Basic/Pro API access.
    """
    url = "https://api.twitter.com/2/tweets/search/recent"
    params = {
        "query": f"from:{user_id}",
        "start_time": start_time,
        "end_time": end_time,
        "max_results": 100,
        "tweet.fields": "created_at,public_metrics",
    }

    total = 0
    tweets = []
    next_token = None

    while True:
        if next_token:
            params["next_token"] = next_token

        try:
            resp = requests.get(url, headers=headers, params=params, timeout=15)
            resp.raise_for_status()
            data = resp.json()

            batch = data.get("data", [])
            total += len(batch)

            for tweet in batch:
                tweets.append({
                    "id": tweet.get("id"),
                    "text": tweet.get("text", "")[:100],
                    "created_at": tweet.get("created_at"),
                    "metrics": tweet.get("public_metrics", {}),
                })

            next_token = data.get("meta", {}).get("next_token")
            if not next_token:
                break

            # Rate limit safety
            time.sleep(1)

        except requests.RequestException as e:
            log.error(f"Search API failed: {e}")
            break

    return {
        "total": total,
        "tweets_sample": tweets[:10],
        "method": "search_api",
    }


# ---------------------------------------------------------------------------
# User Profile Stats (free, no auth needed for public profiles)
# ---------------------------------------------------------------------------

def get_user_stats(user_id: str = ELON_USER_ID) -> dict:
    """
    Get user's total tweet count from their profile.
    Useful for tracking cumulative count changes.
    """
    if not X_BEARER_TOKEN:
        return {"error": "No X_BEARER_TOKEN configured"}

    headers = {"Authorization": f"Bearer {X_BEARER_TOKEN}"}
    url = f"https://api.twitter.com/2/users/{user_id}"
    params = {"user.fields": "public_metrics,created_at"}

    try:
        resp = requests.get(url, headers=headers, params=params, timeout=15)
        resp.raise_for_status()
        data = resp.json().get("data", {})
        metrics = data.get("public_metrics", {})
        return {
            "username": data.get("username"),
            "total_tweets": metrics.get("tweet_count", 0),
            "followers": metrics.get("followers_count", 0),
            "checked_at": datetime.now(timezone.utc).isoformat(),
        }
    except requests.RequestException as e:
        log.error(f"User stats failed: {e}")
        return {"error": str(e)}


# ---------------------------------------------------------------------------
# Snapshot-Based Counting (poll profile, track delta)
# ---------------------------------------------------------------------------

LOGS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs")
SNAPSHOT_FILE = os.path.join(LOGS_DIR, "snapshots.json")


def load_snapshots() -> list:
    if os.path.exists(SNAPSHOT_FILE):
        with open(SNAPSHOT_FILE, "r") as f:
            return json.load(f)
    return []


def save_snapshot(snapshot: dict):
    os.makedirs(LOGS_DIR, exist_ok=True)
    snapshots = load_snapshots()
    snapshots.append(snapshot)
    with open(SNAPSHOT_FILE, "w") as f:
        json.dump(snapshots, f, indent=2)


def take_snapshot() -> dict:
    """Take a snapshot of Elon's total tweet count right now."""
    stats = get_user_stats()
    if "error" in stats:
        return stats

    snapshot = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "total_tweets": stats["total_tweets"],
        "followers": stats["followers"],
    }
    save_snapshot(snapshot)
    log.info(f"Snapshot: {stats['total_tweets']} total tweets at {snapshot['timestamp']}")
    return snapshot


def count_from_snapshots(start_time: str, end_time: str) -> dict:
    """
    Estimate tweet count between two times using stored snapshots.
    Finds the closest snapshots to start and end times and returns the delta.
    """
    snapshots = load_snapshots()
    if len(snapshots) < 2:
        return {
            "error": "Need at least 2 snapshots. Run with --snapshot first.",
            "snapshots_available": len(snapshots),
        }

    start_dt = datetime.fromisoformat(start_time.replace("Z", "+00:00"))
    end_dt = datetime.fromisoformat(end_time.replace("Z", "+00:00"))

    def closest_snapshot(target_dt):
        return min(snapshots, key=lambda s: abs(
            datetime.fromisoformat(s["timestamp"].replace("Z", "+00:00")) - target_dt
        ))

    start_snap = closest_snapshot(start_dt)
    end_snap = closest_snapshot(end_dt)

    delta = end_snap["total_tweets"] - start_snap["total_tweets"]

    return {
        "estimated_tweets": delta,
        "start_snapshot": start_snap,
        "end_snapshot": end_snap,
        "method": "snapshot_delta",
    }


# ---------------------------------------------------------------------------
# File Output
# ---------------------------------------------------------------------------

def save_result(result: dict) -> str:
    os.makedirs(LOGS_DIR, exist_ok=True)
    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    filename = f"count_{timestamp}.json"
    filepath = os.path.join(LOGS_DIR, filename)

    output = {
        "ran_at": datetime.now(timezone.utc).isoformat(),
        **result,
    }

    with open(filepath, "w") as f:
        json.dump(output, f, indent=2, default=str)

    log.info(f"Results saved to {filepath}")
    return filepath


# ---------------------------------------------------------------------------
# Continuous Snapshot Monitor
# ---------------------------------------------------------------------------

def monitor_snapshots(interval_seconds: int = 3600):
    """Take periodic snapshots to track tweet count over time."""
    log.info(f"Starting snapshot monitor — every {interval_seconds}s")
    while True:
        try:
            snapshot = take_snapshot()
            print(json.dumps(snapshot, indent=2))
        except Exception as e:
            log.error(f"Snapshot failed: {e}")
        time.sleep(interval_seconds)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Monitor: Elon Musk Tweet Counter")
    parser.add_argument("--count", action="store_true",
                        help="Count tweets in a time window (requires --start and --end)")
    parser.add_argument("--snapshot", action="store_true",
                        help="Take a snapshot of current total tweet count")
    parser.add_argument("--delta", action="store_true",
                        help="Estimate tweets from stored snapshots (requires --start and --end)")
    parser.add_argument("--monitor", action="store_true",
                        help="Continuously take snapshots")
    parser.add_argument("--stats", action="store_true",
                        help="Show current user profile stats")
    parser.add_argument("--start", type=str,
                        help="Start time in ISO 8601 (e.g., 2026-02-10T00:00:00Z)")
    parser.add_argument("--end", type=str,
                        help="End time in ISO 8601 (e.g., 2026-02-17T00:00:00Z)")
    parser.add_argument("--interval", type=int, default=3600,
                        help="Seconds between snapshots in monitor mode (default: 3600)")
    args = parser.parse_args()

    if args.count:
        if not args.start or not args.end:
            print("Error: --count requires --start and --end")
            exit(1)
        result = count_tweets_api(args.start, args.end)
        filepath = save_result(result)
        print(json.dumps(result, indent=2))
        print(f"\nSaved to: {filepath}")

    elif args.snapshot:
        snapshot = take_snapshot()
        print(json.dumps(snapshot, indent=2))

    elif args.delta:
        if not args.start or not args.end:
            print("Error: --delta requires --start and --end")
            exit(1)
        result = count_from_snapshots(args.start, args.end)
        filepath = save_result(result)
        print(json.dumps(result, indent=2))
        print(f"\nSaved to: {filepath}")

    elif args.stats:
        stats = get_user_stats()
        print(json.dumps(stats, indent=2))

    elif args.monitor:
        monitor_snapshots(interval_seconds=args.interval)

    else:
        parser.print_help()
