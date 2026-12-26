"""Run every tool on every file, count the user-authored lines, measure the installs."""

import json
import os
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).parent
TOOLS = ROOT / "tools"
DATA = ROOT / "data"
DP_DEV = ROOT / "envs" / "dataprof016" / "Scripts" / "python.exe"
JAVA_HOME = os.environ.get("JAVA_HOME", "C:/Program Files/Eclipse Adoptium/jdk-17.0.20.101-hotspot")

# (tool, scenario, script, env python, config files, needs baseline arg)
RUNS = [
    ("dataprof", "A rules", "dataprof_rules.py", DP_DEV, [], None),
    ("soda", "A rules", "soda_rules.py", "soda435", ["configs/soda/ds.yml", "configs/soda/contract.yml"], None),
    ("pandera", "A rules", "pandera_rules.py", "pandera0371", [], None),
    ("gx", "A rules", "gx_rules.py", "gx125", [], None),
    ("dqx", "A rules", "dqx_rules.py", "dqx0172", ["configs/dqx/checks.yml"], None),
    ("dataprof", "B learned", "dataprof_learned.py", DP_DEV, [], "work/accepted.json"),
    ("dataprof", "B starter policy", "dataprof_starter.py", DP_DEV, [], "work/accepted.json"),
    ("pandera", "B learned", "pandera_learned.py", "pandera0371", [], "data/accepted.csv"),
    ("dqx", "B learned", "dqx_learned.py", "dqx0172", [], "data/accepted.csv"),
    ("dataprof", "C zero", "dataprof_zero.py", DP_DEV, [], None),
    ("ydata", "C zero", "ydata_zero.py", "ydata4184", [], None),
]
FILES = ["accepted", "clean", "today"]
DEFECTS = [f"D{d}" for d in range(1, 8)]


def py(env):
    return str(env) if isinstance(env, Path) else str(ROOT / "envs" / env / "Scripts" / "python.exe")


def code_lines(text):
    return [ln for ln in text.splitlines() if ln.strip() and not ln.strip().startswith("#")]


def user_lines(script, configs):
    src = (TOOLS / script).read_text()
    block = re.search(r"# >>> user\n(.*?)# <<< user", src, re.S)
    assert block, script
    n = len(code_lines(block.group(1)))
    return n + sum(len(code_lines((ROOT / c).read_text())) for c in configs)


def footprint(env):
    site = ROOT / "envs" / env / "Lib" / "site-packages"
    dists = [d for d in site.glob("*.dist-info")]
    size = sum(f.stat().st_size for f in site.rglob("*") if f.is_file())
    return {"packages": len(dists), "mb": round(size / 1e6)}


def tool_env():
    return dict(os.environ, JAVA_HOME=JAVA_HOME, PYSPARK_PYTHON=py("dqx0172"), PYTHONIOENCODING="utf-8")


def run_one(script, envname, base, path, env):
    args = [py(envname), script, str(path)] + ([str(ROOT / base)] if base else [])
    t0 = time.perf_counter()
    p = subprocess.run(args, cwd=TOOLS, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
    dt = time.perf_counter() - t0
    line = next((ln for ln in p.stdout.splitlines() if ln.startswith("RESULT ")), None)
    res = json.loads(line[7:]) if line else {"passed": None, "failed": [], "note": (p.stderr or p.stdout)[-600:]}
    return dt, res


def singles(env):
    """Which defects a tool catches when each one is alone in the file. Tools in parallel, files one by one."""

    def tool_runs(run):
        tool, scenario, script, envname, _, base = run
        return [
            {"tool": tool, "scenario": scenario, "defect": d, **run_one(script, envname, base, ROOT / "work" / f"only_{d}.csv", env)[1]}
            for d in DEFECTS
        ]

    with ThreadPoolExecutor(4) as pool:
        return [r for rows in pool.map(tool_runs, RUNS) for r in rows]


def main():
    subprocess.run([str(DP_DEV), "-c", f"import dataprof as dp; dp.profile(r'{DATA / 'accepted.csv'}').save(r'{ROOT / 'work' / 'accepted.json'}')"], check=True)
    (ROOT / "work" / "orders.duckdb").unlink(missing_ok=True)  # an older DuckDB cannot open a newer one's file
    env = tool_env()
    out = []
    for tool, scenario, script, envname, configs, base in RUNS:
        for f in FILES:
            dt, res = run_one(script, envname, base, DATA / f"{f}.csv", env)
            out.append({"tool": tool, "scenario": scenario, "file": f, "seconds": round(dt, 1), **res})
            print(f"{tool:9} {scenario:10} {f:9} {dt:5.1f}s passed={res['passed']} {res['failed']}", flush=True)
    alone = singles(env)
    for tool, scenario, *_ in RUNS:
        cells = {r["defect"]: r for r in alone if (r["tool"], r["scenario"]) == (tool, scenario)}
        print(f"{tool:9} {scenario:16}", {d: ("fail" if c["passed"] is False else c["passed"], c["failed"]) for d, c in cells.items()})
    meta = {
        "lines": {f"{t}|{s}": user_lines(sc, c) for t, s, sc, _, c, _ in RUNS},
        "footprint": {e: footprint(e) for e in ["dataprof016", "soda435", "pandera0371", "gx125", "dqx0172", "ydata4184"]},
        "python": sys.version,
    }
    (ROOT / "results.json").write_text(json.dumps({"runs": out, "single_defects": alone, "meta": meta}, indent=1))
    print(json.dumps(meta, indent=1))


if __name__ == "__main__":
    main()
