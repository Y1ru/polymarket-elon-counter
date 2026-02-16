# Polymarket Monitor: Elon Musk Tweet Counter

Counts Elon Musk's posts on X (Twitter) within a time window for Polymarket markets like "How many times will @elonmusk tweet between Feb 10-17?"

## How It Works

### Three Counting Methods

| Method | API Access Needed | Accuracy | Cost |
|--------|------------------|----------|------|
| **Tweet Counts API** | Academic/Enterprise | Exact | Paid |
| **Search API** | Basic/Pro | Exact (last 7 days) | Free tier available |
| **Snapshot Delta** | Basic | Estimated | Free tier available |

### Snapshot Method (Recommended for Free Tier)

The smartest approach for free API access:

1. **Take a snapshot** at the start of the Polymarket window → saves Elon's total tweet count
2. **Take another snapshot** at the end of the window
3. **Calculate the delta** → that's how many tweets he posted

```
Snapshot at Feb 10 00:00 → total_tweets: 42,891
Snapshot at Feb 17 00:00 → total_tweets: 43,214
Delta = 323 tweets in that week
```

You can also run the monitor continuously to take hourly snapshots, giving you a granular timeline.

## Setup

```bash
pip install -r requirements.txt

# Add your X API Bearer Token
cp .env.example .env
# Get a token at https://developer.x.com/en/portal/dashboard
```

## Usage

```bash
# Show Elon's current profile stats
python3 counter.py --stats

# Take a snapshot of current total tweet count
python3 counter.py --snapshot

# Count tweets in a time window (requires search API access)
python3 counter.py --count --start 2026-02-10T00:00:00Z --end 2026-02-17T00:00:00Z

# Estimate from stored snapshots
python3 counter.py --delta --start 2026-02-10T00:00:00Z --end 2026-02-17T00:00:00Z

# Continuous monitoring (snapshot every hour)
python3 counter.py --monitor

# Custom snapshot interval (every 30 min)
python3 counter.py --monitor --interval 1800
```

## Sample Output

### --stats
```json
{
  "username": "elonmusk",
  "total_tweets": 43214,
  "followers": 210432567,
  "checked_at": "2026-02-16T18:00:00+00:00"
}
```

### --delta
```json
{
  "estimated_tweets": 323,
  "start_snapshot": { "timestamp": "2026-02-10T00:00:00+00:00", "total_tweets": 42891 },
  "end_snapshot": { "timestamp": "2026-02-17T00:00:00+00:00", "total_tweets": 43214 },
  "method": "snapshot_delta"
}
```

## Files

```
polymarket-elon-counter/
├── counter.py         # Main script
├── requirements.txt   # Python dependencies
├── .env.example       # API token template
├── README.md          # This file
└── logs/
    ├── snapshots.json # Rolling snapshot history
    └── count_*.json   # Timestamped count results
```

## Strategy Tips

- Start taking snapshots **before** the Polymarket window opens
- Hourly snapshots let you project the final count mid-week
- Elon tweets more during controversies and product launches — watch for those
