import os
import sys
from datetime import datetime, timedelta
from urllib.request import urlretrieve

def build_url(template, date):
  dd = date.strftime("%d")
  mon = date.strftime("%b").upper()
  yyyy = date.strftime("%Y")
  return (
    template.replace("{DD}", dd)
    .replace("{MON}", mon)
    .replace("{YYYY}", yyyy)
  )

def download_range(template, start, end, out_dir):
  current = start
  os.makedirs(out_dir, exist_ok=True)

  while current <= end:
    url = build_url(template, current)
    filename = f"bhavcopy_{current.strftime('%Y-%m-%d')}.csv"
    path = os.path.join(out_dir, filename)
    try:
      urlretrieve(url, path)
      print(f"Downloaded {url} -> {path}")
    except Exception as exc:
      print(f"Failed {url}: {exc}")
    current += timedelta(days=1)

def main():
  template = os.getenv("BHAVCOPY_URL_TEMPLATE", "")
  if not template:
    print("Missing BHAVCOPY_URL_TEMPLATE in environment.")
    sys.exit(1)

  if len(sys.argv) < 3:
    print("Usage: python bhavcopy_download.py YYYY-MM-DD YYYY-MM-DD [out_dir]")
    sys.exit(1)

  start = datetime.strptime(sys.argv[1], "%Y-%m-%d")
  end = datetime.strptime(sys.argv[2], "%Y-%m-%d")
  out_dir = sys.argv[3] if len(sys.argv) > 3 else "./data/raw"

  download_range(template, start, end, out_dir)

if __name__ == "__main__":
  main()
