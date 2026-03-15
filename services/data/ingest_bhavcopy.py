import os
import subprocess
import sys

def run(cmd, cwd=None):
  print(f"$ {' '.join(cmd)}")
  result = subprocess.run(cmd, cwd=cwd)
  if result.returncode != 0:
    raise SystemExit(result.returncode)

def main():
  start = os.getenv("BHAVCOPY_START", "")
  end = os.getenv("BHAVCOPY_END", "")
  output_dir = os.getenv("BHAVCOPY_OUTPUT_DIR", "./data/raw")

  if not start or not end:
    print("Missing BHAVCOPY_START or BHAVCOPY_END in environment.")
    print("Example: BHAVCOPY_START=2010-01-01 BHAVCOPY_END=2024-12-31")
    sys.exit(1)

  # Requires bhav-copy CLI installed: pip install bhav-copy
  cmd = [
    "bhavcopy",
    "sync",
    "nse",
    "--type",
    "equity",
    "--start",
    start,
    "--end",
    end,
    "--output",
    output_dir
  ]

  run(cmd)

if __name__ == "__main__":
  main()
