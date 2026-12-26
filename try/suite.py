"""Every test file by itself, with a time limit, and how much of the disk it uses."""

import concurrent.futures
import shutil
import subprocess
import sys
from pathlib import Path

LIMIT = 150


def run(file):
    before = shutil.disk_usage(".").free
    try:
        done = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "-x" if "--first" in sys.argv else "-q", "--maxfail=60", "--tb=short", "-p", "no:cacheprovider", str(file)],
            capture_output=True, timeout=LIMIT, encoding="utf-8", errors="replace",
        )  # fmt: skip
        out = done.stdout + done.stderr
    except subprocess.TimeoutExpired as e:
        out = (e.stdout or b"").decode("utf-8", "replace")[-6000:] + f"\nTOOK MORE THAN {LIMIT} s"
        subprocess.run(["taskkill", "/f", "/im", "llama-server.exe"], capture_output=True)
    used = (before - shutil.disk_usage(".").free) / 1e6
    return file, out, used


files = sorted(Path("tests").glob("test_*.py"))
with concurrent.futures.ThreadPoolExecutor(4) as pool:
    results = list(pool.map(run, files))
for file, out, used in results:
    lines = out.strip().splitlines()
    print(f"{file.name:28} {used:8.0f} MB  {lines[-1][:150] if lines else 'nothing'}")
for file, out, used in results:
    last = out.strip().splitlines()[-1] if out.strip() else ""
    if "failed" in last or "error" in last or "TOOK" in last:
        print(f"\n######## {file.name}\n" + "\n".join(out.strip().splitlines()[-260:]))
