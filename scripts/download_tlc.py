"""Download NYC TLC Yellow Taxi parquet files + the zone lookup (stdlib only, run on the host).

    python scripts/download_tlc.py                       # 2024-01..2024-03
    python scripts/download_tlc.py --start 2024-04 --months 6
"""
import argparse
import urllib.request
from pathlib import Path

BASE = "https://d37ci6vzurychx.cloudfront.net"
ROOT = Path(__file__).resolve().parent.parent / "data"


def fetch(url: str, dest: Path) -> None:
    if dest.exists() and dest.stat().st_size > 0:
        print(f"skip   {dest.name} (exists)")
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    print(f"get    {url}")
    urllib.request.urlretrieve(url, tmp)
    tmp.rename(dest)
    print(f"saved  {dest.name} ({dest.stat().st_size / 1e6:.1f} MB)")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default="2024-01", help="first month, YYYY-MM")
    ap.add_argument("--months", type=int, default=3)
    a = ap.parse_args()

    y, m = map(int, a.start.split("-"))
    for _ in range(a.months):
        name = f"yellow_tripdata_{y:04d}-{m:02d}.parquet"
        fetch(f"{BASE}/trip-data/{name}", ROOT / "raw" / name)
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)

    fetch(f"{BASE}/misc/taxi_zone_lookup.csv", ROOT / "ref" / "taxi_zone_lookup.csv")


if __name__ == "__main__":
    main()
