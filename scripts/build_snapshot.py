"""Refresh the fallback CSV with actual official feed data; keep old data on failure."""
import logging
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pandas as pd
from source_check import SNAPSHOT, fetch_live_sources


def main():
    try:
        rows = fetch_live_sources()
        SNAPSHOT.parent.mkdir(parents=True, exist_ok=True)
        temporary = SNAPSHOT.with_suffix(".tmp")
        pd.DataFrame(rows, columns=["title", "link", "date", "description"]).to_csv(temporary, index=False)
        temporary.replace(SNAPSHOT)
        print(f"Saved {len(rows)} announcements; newest announcement: {rows[0]['date']}.")
        return 0
    except Exception:
        logging.exception("Could not refresh snapshot; any existing copy is unchanged")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
