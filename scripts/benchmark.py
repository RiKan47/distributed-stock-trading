#!/usr/bin/env python3
"""Run repeatable native k6 trading measurements against a fresh local cluster."""

import argparse
import datetime as dt
import json
import os
import pathlib
import platform
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import uuid

from walkthrough import Cluster, ROOT


SCRIPT = ROOT / "load" / "trading.js"
DEFAULT_VUS = [1, 8, 16]
MAX_VUS = 64
MAX_ITERATIONS = 2000
MAX_REPEATS = 10


def resolve_k6(requested):
    candidate = requested or shutil.which("k6")
    if candidate is None:
        fallback = pathlib.Path.home() / ".local" / "bin" / "k6"
        candidate = str(fallback) if fallback.is_file() else None
    if candidate is None:
        raise RuntimeError("k6 was not found on PATH or at ~/.local/bin/k6")
    path = shutil.which(candidate) or candidate
    if not pathlib.Path(path).is_file():
        raise RuntimeError(f"k6 executable does not exist: {path}")
    return str(pathlib.Path(path).resolve())


def command_output(args):
    return subprocess.run(
        args,
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def metadata(k6_path):
    try:
        commit = command_output(["git", "rev-parse", "HEAD"])
        dirty = bool(command_output(["git", "status", "--porcelain"]))
    except (OSError, subprocess.CalledProcessError):
        commit, dirty = None, None
    k6_version = command_output([k6_path, "version"])
    uname = platform.uname()
    return {
        "started_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "git_commit": commit,
        "git_dirty": dirty,
        "host": {
            "system": uname.system,
            "release": uname.release,
            "machine": uname.machine,
            "processor": platform.processor(),
            "logical_cpu_count": os.cpu_count(),
            "platform": platform.platform(),
        },
        "python": sys.version,
        "k6": k6_version,
    }


def read_summary(path):
    with path.open() as stream:
        return json.load(stream)


def verify_ledger(directory, expected_intents):
    database = pathlib.Path(directory) / "catalog.csv.sqlite3"
    if not database.is_file():
        raise RuntimeError(f"catalog ledger was not created: {database}")
    connection = sqlite3.connect(f"file:{database}?mode=ro", uri=True, timeout=5)
    try:
        count, distinct_ids = connection.execute(
            "SELECT COUNT(*), COUNT(DISTINCT request_id) FROM trades"
        ).fetchone()
        groups = connection.execute(
            "SELECT type, SUM(quantity) FROM trades WHERE name = ? GROUP BY type",
            ("GameStart",),
        ).fetchall()
        stock_row = connection.execute(
            "SELECT quantity FROM stocks WHERE name = ?", ("GameStart",)
        ).fetchone()
    finally:
        connection.close()

    if stock_row is None:
        raise RuntimeError("GameStart is missing from the catalog ledger")
    totals = {order_type: quantity for order_type, quantity in groups}
    expected_quantity = 1000 - totals.get("buy", 0) + totals.get("sell", 0)
    verification = {
        "trade_rows": count,
        "distinct_request_ids": distinct_ids,
        "executed_intents": expected_intents,
        "game_start_quantity": stock_row[0],
        "quantity_from_trade_rows": expected_quantity,
        "matches_executed_intents": count == expected_intents,
        "request_ids_unique": distinct_ids == count,
        "inventory_matches_trade_rows": stock_row[0] == expected_quantity,
    }
    if not all((
        verification["matches_executed_intents"],
        verification["request_ids_unique"],
        verification["inventory_matches_trade_rows"],
    )):
        raise RuntimeError(f"catalog ledger verification failed: {verification}")
    return verification


def validate_summary(summary, expected_iterations):
    counters = summary.get("counters", {})
    checks = summary.get("checks", {}).get("rate")
    http_failures = summary.get("http_req_failed", {}).get("rate")
    journey_rate = summary.get("journey_ok", {}).get("rate")
    if counters.get("journeys") != expected_iterations:
        raise RuntimeError(f"journey count mismatch: expected {expected_iterations}, got {counters.get('journeys')}")
    if counters.get("intents") != expected_iterations:
        raise RuntimeError(f"intent count mismatch: expected {expected_iterations}, got {counters.get('intents')}")
    if checks != 1 or http_failures != 0 or journey_rate != 1:
        raise RuntimeError(
            f"k6 checks failed: checks={checks}, http_req_failed={http_failures}, journey_ok={journey_rate}"
        )
    metrics = summary.get("metrics", {})
    completed = metrics.get("iterations", {}).get("values", {}).get("count")
    successful = metrics.get("journey_ok", {}).get("values", {}).get("passes")
    if completed != expected_iterations or successful != expected_iterations:
        raise RuntimeError(f"incomplete workload: iterations={completed}, successful journeys={successful}")
    duration = summary.get("journey_duration_ms", {})
    if not isinstance(duration.get("p99"), (int, float)):
        raise RuntimeError(f"p99 journey duration is missing: {duration}")


def run_one(k6_path, vus, iterations, repeat, timeout):
    expected_intents = iterations
    with tempfile.TemporaryDirectory(prefix="stock-k6-") as directory:
        result_path = pathlib.Path(directory) / "k6-summary.json"
        run_id = uuid.uuid4().hex
        with Cluster(directory) as cluster:
            environment = {
                **os.environ,
                "BASE_URL": f"http://127.0.0.1:{cluster.frontend}",
                "VUS": str(vus),
                "ITERATIONS": str(iterations),
                "RUN_ID": run_id,
                "RESULT_FILE": str(result_path),
            }
            command = [k6_path, "run", "--quiet", str(SCRIPT)]
            completed = subprocess.run(
                command,
                cwd=ROOT,
                env=environment,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            stdout = completed.stdout.strip()
            stderr = completed.stderr.strip()
            if not result_path.is_file():
                raise RuntimeError(
                    f"k6 did not write its summary (exit {completed.returncode})\n{stdout}\n{stderr}"
                )
            summary = read_summary(result_path)
            ledger = verify_ledger(directory, expected_intents)
            if completed.returncode != 0:
                raise RuntimeError(
                    f"k6 exited {completed.returncode}\n{stdout}\n{stderr}\nsummary={summary}"
                )
            validate_summary(summary, iterations)
        return {
            "vus": vus,
            "iterations": iterations,
            "repeat": repeat,
            "status": "passed",
            "summary": summary,
            "ledger": ledger,
            "k6_stdout": stdout,
            "k6_stderr": stderr,
        }


def positive_int(value):
    try:
        number = int(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError("must be an integer") from error
    if number <= 0:
        raise argparse.ArgumentTypeError("must be positive")
    return number


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vus", nargs="+", type=positive_int, default=DEFAULT_VUS)
    parser.add_argument("--iterations", type=positive_int, default=300, help="total shared iterations per run")
    parser.add_argument("--repeats", type=positive_int, default=3)
    parser.add_argument("--output", type=pathlib.Path, default=ROOT / "docs" / "k6-results.json")
    parser.add_argument("--k6", help="k6 executable path; otherwise use PATH or ~/.local/bin/k6")
    parser.add_argument("--timeout", type=positive_int, default=180, help="maximum seconds for each k6 run")
    args = parser.parse_args()

    if any(vus > MAX_VUS for vus in args.vus):
        parser.error(f"--vus values must be at most {MAX_VUS}")
    if args.iterations < max(args.vus):
        parser.error("--iterations must be at least the largest --vus value")
    if args.iterations > MAX_ITERATIONS:
        parser.error(f"--iterations must be at most {MAX_ITERATIONS}")
    if args.repeats > MAX_REPEATS:
        parser.error(f"--repeats must be at most {MAX_REPEATS}")
    if args.timeout > 7200:
        parser.error("--timeout must be at most 7200 seconds")

    try:
        k6_path = resolve_k6(args.k6)
        run_metadata = metadata(k6_path)
    except (OSError, RuntimeError, subprocess.CalledProcessError) as error:
        parser.error(str(error))

    artifact = {
        "schema_version": 1,
        "metadata": run_metadata,
        "scope": {
            "mode": "native same-host measurement",
            "cluster": "fresh local catalog, frontend, and three order-service processes per run",
            "load_generator": "k6 runs on the same host as the service processes",
            "interpretation": "results describe this host and run configuration; they are not a production or cross-host capacity claim",
        },
        "configuration": {
            "vus": args.vus,
            "iterations_per_run": args.iterations,
            "repeats_per_vu_count": args.repeats,
            "scenario": "shared-iterations; alternating per-VU buy/sell; stock lookup, trade, order lookup; same-key replay every fifth VU iteration",
            "k6_thresholds": {"checks": "rate==1", "http_req_failed": "rate==0", "journey_ok": "rate==1"},
        },
        "runs": [],
    }

    failures = 0
    for vus in args.vus:
        for repeat in range(1, args.repeats + 1):
            print(f"Running VUs={vus}, iterations={args.iterations}, repeat={repeat}/{args.repeats}...", flush=True)
            try:
                run = run_one(k6_path, vus, args.iterations, repeat, args.timeout)
            except Exception as error:
                failures += 1
                run = {
                    "vus": vus,
                    "iterations": args.iterations,
                    "repeat": repeat,
                    "status": "failed",
                    "error": str(error),
                }
            artifact["runs"].append(run)
            print(f"  {run['status']}", flush=True)

    artifact["finished_utc"] = dt.datetime.now(dt.timezone.utc).isoformat()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(artifact, indent=2) + "\n")
    passed = len(artifact["runs"]) - failures
    print(f"Wrote {len(artifact['runs'])} run records to {args.output} ({passed} passed, {failures} failed).")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
