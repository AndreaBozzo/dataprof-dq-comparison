"""Time and peak memory of the scenario A script on a clean file of growing size: python scale.py [rows ...]

Same scripts and environments as run.py. The peak adds up the resident memory of the process and its children,
sampled every 50 ms, so DQX includes its JVM. Needs psutil: uv run --no-project --with psutil python scale.py
"""

import json
import random
import subprocess
import sys
import time

import psutil

import run
from make_data import base_rows, write

FIELDS = ["order_id", "customer_id", "amount", "email", "country", "status", "created_at"]
SCRIPTS = [(tool, script, env) for tool, scenario, script, env, _, _ in run.RUNS if scenario == "A rules"]
SCRIPTS.insert(1, ("dataprof exact key", "dataprof_rules_large.py", run.DP_DEV))


def make(rows):
    path = run.ROOT / "work" / f"scale_{rows}.csv"
    if not path.exists():
        write(path, base_rows(random.Random(27), "2026-10-24", 0.02, 1, rows), FIELDS)
    return path


def measure(script, env, path):
    environ = run.tool_env()
    checks = (run.ROOT / "configs" / "dqx" / "checks.yml").read_text()
    rows = int(path.stem.split("_")[1])
    scaled = run.ROOT / "work" / "dqx_checks.yml"  # DQX states the email rule as a row count, 7% of this file
    scaled.write_text(checks.replace("limit: 700}", f"limit: {rows * 7 // 100}}}"))
    environ["DQX_CHECKS"] = str(scaled)
    t0 = time.perf_counter()
    p = subprocess.Popen(
        [run.py(env), script, str(path)], cwd=run.TOOLS, env=environ, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace"
    )
    root, peak = psutil.Process(p.pid), 0
    while p.poll() is None:
        total = 0
        try:
            for proc in [root, *root.children(recursive=True)]:
                total += proc.memory_info().rss
        except psutil.NoSuchProcess:
            pass
        peak = max(peak, total)
        time.sleep(0.05)
    line = next((ln for ln in p.stdout if ln.startswith("RESULT ")), None)
    result = json.loads(line[7:]) if line else {"passed": None, "note": "no result"}
    return {"seconds": round(time.perf_counter() - t0, 1), "peak_mb": round(peak / 1e6), "passed": result["passed"], "note": result["note"]}


def best(script, env, path):
    """The fastest of three runs (one for DQX, whose start-up dominates), so a cold cache is not measured."""
    runs = [measure(script, env, path) for _ in range(1 if "dqx" in str(env) else 3)]
    return min(runs, key=lambda r: r["seconds"])


def main():
    out = []
    for rows in [int(a) for a in sys.argv[1:]] or [10_000, 1_000_000, 5_000_000]:
        path = make(rows)
        for tool, script, env in SCRIPTS:
            out.append({"tool": tool, "rows": rows, "file_mb": round(path.stat().st_size / 1e6, 1), **best(script, env, path)})
            print(out[-1], flush=True)
    (run.ROOT / "scale.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
