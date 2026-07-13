#!/usr/bin/env python3
"""Frozen validation runner for HW3 (to be executed AFTER implementation).

Usage:
    python validation/private/run_all.py [--exe PATH] [--obj PATH] [--quick]

It does NOT rebuild the implementation. It:
  0. verifies the frozen manifest (validation/private/test_manifest.sha256);
  1. runs the official examples as exact-output CLI tests (gating);
  2. runs the materialized deterministic CLI tests (gating);
  3. builds api_harness.c + dflow_calc.o with `python -m ziglang cc
     -std=c99 -Wall -O2` and runs it (gating);
  4. runs randomized differential tests (2200 small + 104 large; gating);
  5. runs stress traces + a linear-scaling timing check (stress gating,
     timing is WARN-only);
  6. runs community fixtures as a SECONDARY, NON-GATING category, judged
     against the validator oracle; community-expected-vs-oracle
     disagreements are reported, never adopted;
  7. writes machine-readable results to validation/work/results/results.json
     and a public summary to validation/public/validation_summary.md.

Output normalization everywhere: \r\n -> \n ONLY.
"""
import argparse
import hashlib
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))          # validation/private
VAL = os.path.dirname(HERE)                                 # validation
ROOT = os.path.dirname(VAL)                                 # project root
sys.path.insert(0, HERE)
import oracle
import gen_random
import gen_stress

RESULTS_DIR = os.path.join(VAL, "work", "results")
FAIL_DIR = os.path.join(RESULTS_DIR, "failures")
WORKTMP = os.path.join(VAL, "work", "tmp")

TIMEOUT_SMALL = 60
TIMEOUT_LARGE = 300
TIMEOUT_HARNESS = 600


def norm(b):
    return b.decode("utf-8", errors="replace").replace("\r\n", "\n")


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def manifest_entries():
    out = []
    for dp, dns, fns in os.walk(HERE):
        dns[:] = sorted(d for d in dns if d != "__pycache__")
        for fn in sorted(fns):
            if fn.endswith((".pyc", ".pyo")):
                continue
            p = os.path.join(dp, fn)
            rel = os.path.relpath(p, HERE).replace("\\", "/")
            if rel == "test_manifest.sha256":
                continue
            out.append((rel, sha256_file(p)))
    return out


def verify_manifest():
    mpath = os.path.join(HERE, "test_manifest.sha256")
    if not os.path.exists(mpath):
        return False, "MISSING test_manifest.sha256", None
    with open(mpath, "r", encoding="utf-8") as f:
        frozen = {}
        for line in f:
            line = line.rstrip("\n")
            if not line:
                continue
            h, rel = line.split("  ", 1)
            frozen[rel] = h
    current = dict(manifest_entries())
    problems = []
    for rel, h in frozen.items():
        if rel not in current:
            problems.append("missing: " + rel)
        elif current[rel] != h:
            problems.append("modified: " + rel)
    for rel in current:
        if rel not in frozen:
            problems.append("unexpected new file: " + rel)
    return (not problems), "; ".join(problems) or "ok", sha256_file(mpath)


def run_cmd(args, cwd, timeout):
    t0 = time.perf_counter()
    try:
        p = subprocess.run(args, cwd=cwd, capture_output=True, timeout=timeout)
        return p.returncode, norm(p.stdout), norm(p.stderr), time.perf_counter() - t0, False
    except subprocess.TimeoutExpired:
        return None, "", "", time.perf_counter() - t0, True


class Cat:
    def __init__(self, name, gating=True):
        self.name = name
        self.gating = gating
        self.passed = 0
        self.failed = 0
        self.warns = []
        self.failures = []

    def record(self, test_id, ok, reason="", diff_text=None):
        if ok:
            self.passed += 1
        else:
            self.failed += 1
            self.failures.append({"id": test_id, "reason": reason})
            if diff_text is not None:
                os.makedirs(FAIL_DIR, exist_ok=True)
                fn = os.path.join(FAIL_DIR, "%s__%s.txt" % (self.name, test_id.replace("/", "_")))
                with open(fn, "w", encoding="utf-8", newline="\n") as f:
                    f.write(diff_text)


def cli_case(cat, test_id, exe, cwd, lat_arg, trc_arg, queries, expected, timeout):
    rc, out, err, dt, to = run_cmd([exe, lat_arg, trc_arg] + queries, cwd, timeout)
    if to:
        cat.record(test_id, False, "TIMEOUT after %ds" % timeout)
        return
    ok = (rc == 0) and (out == expected) and (err == "")
    reason = []
    if rc != 0:
        reason.append("exit=%s" % rc)
    if err:
        reason.append("nonempty stderr")
    if out != expected:
        reason.append("stdout mismatch")
    cat.record(test_id, ok, "; ".join(reason),
               None if ok else "--- expected ---\n%s--- actual (rc=%s, %.2fs) ---\n%s--- stderr ---\n%s"
               % (expected, rc, dt, out, err))
    return dt


def load(p):
    with open(p, "rb") as f:
        return norm(f.read())


def run_official(exe):
    cat = Cat("official")
    ex = os.path.join(ROOT, "examples")
    cases = [
        ("example1", "example1.in", "opcode1-example1.out",
         ["p0", "p3", "p5", "p7", "p9", "d3", "d9"]),
        ("example2", "example2.in", "opcode1-example2.out",
         ["p0", "p10", "p14", "d4", "d14"]),
    ]
    for tid, trc, outf, q in cases:
        exp_lines = load(os.path.join(ex, outf)).split("\n")
        assert exp_lines[0].startswith("#")
        expected = "\n".join(exp_lines[1:])
        if not expected.endswith("\n"):
            expected += ""
        cli_case(cat, tid, exe, ex, "opcode1.dat", trc, q, expected, TIMEOUT_SMALL)
    return cat


def run_deterministic(exe):
    cat = Cat("deterministic")
    base = os.path.join(HERE, "tests", "det")
    for name in sorted(os.listdir(base)):
        d = os.path.join(base, name)
        if not os.path.isdir(d):
            continue
        queries = load(os.path.join(d, "cmd.txt")).split()
        expected = load(os.path.join(d, "expected.out"))
        tmo = TIMEOUT_LARGE if "large" in name else TIMEOUT_SMALL
        cli_case(cat, name, exe, d, "lat.dat", "trace.in", queries, expected, tmo)
    return cat


def build_and_run_harness(obj):
    cat = Cat("api_harness")
    exe_out = os.path.join(VAL, "work", "api_harness.exe")
    cmd = [sys.executable, "-m", "ziglang", "cc", "-std=c99", "-Wall", "-O2",
           "-I", ROOT, os.path.join(HERE, "api_harness.c"), obj, "-o", exe_out]
    rc, out, err, dt, to = run_cmd(cmd, ROOT, TIMEOUT_HARNESS)
    if to or rc != 0:
        cat.record("harness_build", False, "link failed rc=%s" % rc, out + "\n" + err)
        return cat
    cat.record("harness_build", True)
    rc, out, err, dt, to = run_cmd([exe_out], ROOT, TIMEOUT_HARNESS)
    if to:
        cat.record("harness_run", False, "TIMEOUT")
        return cat
    foreign = [ln for ln in out.split("\n")
               if ln and not (ln.startswith("PASS ") or ln.startswith("FAIL ")
                              or ln.startswith("HARNESS_"))]
    for ln in out.split("\n"):
        if ln.startswith("PASS "):
            cat.record(ln[5:], True)
        elif ln.startswith("FAIL "):
            cat.record(ln[5:].split(":")[0], False, ln)
    cat.record("analyzer_prints_nothing", not foreign and err == "",
               "foreign output lines: %r stderr: %r" % (foreign[:5], err[:200]))
    cat.record("harness_exit_code", rc in (0, 1), "harness crashed rc=%s" % rc)
    return cat


def materialize_and_run(cat, exe, tid, lats, trace, queries, timeout):
    os.makedirs(WORKTMP, exist_ok=True)
    latp = os.path.join(WORKTMP, "lat.dat")
    trcp = os.path.join(WORKTMP, "trace.in")
    with open(latp, "w", newline="\n") as f:
        f.write("".join("%d\n" % v for v in lats))
    with open(trcp, "w", newline="\n") as f:
        f.write("".join("%d %d %d %d\n" % t for t in trace))
    expected = oracle.expected_cli_output("lat.dat", "trace.in", len(lats),
                                          trace, lats, queries)
    return cli_case(cat, tid, exe, WORKTMP, "lat.dat", "trace.in", queries,
                    expected, timeout)


def run_random(exe, quick):
    cat_s = Cat("random_small")
    n_small = 200 if quick else gen_random.N_SMALL
    for k in range(n_small):
        lats, trace, queries = gen_random.gen_small(k)
        materialize_and_run(cat_s, exe, "small_%04d" % k, lats, trace, queries,
                            TIMEOUT_SMALL)
    cat_l = Cat("random_large")
    n_large = 8 if quick else gen_random.N_LARGE
    for k in range(n_large):
        lats, trace, queries = gen_random.gen_large(k)
        materialize_and_run(cat_l, exe, "large_%03d" % k, lats, trace, queries,
                            TIMEOUT_LARGE)
    return cat_s, cat_l


def run_stress(exe):
    cat = Cat("stress")
    times = {}
    for name, fn, n in gen_stress.STRESS:
        trace = fn(n)
        q = gen_stress.queries_for(trace)
        dt = materialize_and_run(cat, exe, name, gen_stress.LAT32, trace, q,
                                 TIMEOUT_LARGE)
        times[name] = dt
    # timing pair (WARN only, non-gating): obvious superlinear blowup check
    tpair = {}
    for name, fn, n in gen_stress.TIMING:
        trace = fn(n)
        q = ["p%d" % (n - 1), "d%d" % (n - 1)]
        dt = materialize_and_run(cat, exe, name, gen_stress.LAT32, trace, q,
                                 TIMEOUT_LARGE)
        tpair[name] = dt
    t1 = tpair.get("timing_chain_25k")
    t2 = tpair.get("timing_chain_100k")
    if t1 and t2 and t1 > 0:
        ratio = t2 / t1
        if ratio > 12 and t2 > 3.0:
            cat.warns.append("timing: 4x input took %.1fx time (t25k=%.2fs t100k=%.2fs)"
                             " - suspected superlinear analysis" % (ratio, t1, t2))
        else:
            cat.warns.append("timing ok: t25k=%.2fs t100k=%.2fs ratio=%.1f"
                             % (t1, t2, ratio))
    return cat


def community_cases():
    fx = os.path.join(VAL, "fixtures", "tests")
    cases = []
    for n in range(100):
        cases.append(("random_%d" % n, "./inputs/random/opcode%d" % n,
                      "./inputs/random/test_example%d" % n,
                      "inputs/random/inputscmd", "outputs/random/expected%d.txt" % n))
    for n in range(100):
        cases.append(("one_%d" % n, "./inputs/one/opcode_one%d" % n,
                      "./inputs/one/test_example_one%d" % n,
                      "inputs/one/inputscmd_one", "outputs/one/expected%d.txt" % n))
    cases.append(("two_0", "./inputs/two/opcode_two0", "./inputs/two/test_example_two0",
                  "inputs/two/inputscmd_two", "outputs/two/expected0.txt"))
    for n in range(5):
        cases.append(("three_%d" % n, "./inputs/three/opcode_three%d" % n,
                      "./inputs/three/test_example_three%d" % n,
                      "inputs/three/inputscmd_three", "outputs/three/expected%d.txt" % n))
    for n in range(30):
        cases.append(("four_%d" % n, "./inputs/four/opcode%d" % n,
                      "./inputs/four/test_example%d" % n,
                      "inputs/four/inputscmd", "outputs/four/expected%d.txt" % n))
    for n in range(1, 21):
        cases.append(("segel_%d" % n, "./inputs/segel/opcode%d.dat" % n,
                      "./inputs/segel/example%d.in" % n,
                      "inputs/segel/inputscmd%d.txt" % n,
                      "outputs/segel/expected%d.txt" % n))
    return fx, cases


def run_community(exe, quick):
    """SECONDARY, NON-GATING. Judge the product against the validator ORACLE;
    also report (never adopt) community-expected-vs-oracle disagreements."""
    cat = Cat("community_secondary", gating=False)
    fx, cases = community_cases()
    if quick:
        cases = cases[:10]
    fixture_disagreements = []
    for tid, latf, trcf, cmdf, expf in cases:
        try:
            lt = load(os.path.join(fx, latf))
            tt = load(os.path.join(fx, trcf))
            queries = load(os.path.join(fx, cmdf)).split()
            lats = oracle.parse_latency_file(lt)
            trace = oracle.parse_trace_file(tt)
            num_ops = len(lt.rstrip("\n").split("\n"))
            oracle_exp = oracle.expected_cli_output(latf, trcf, num_ops, trace,
                                                    lats, queries)
            comm_exp = load(os.path.join(fx, expf))
            if oracle_exp.rstrip("\n") != comm_exp.rstrip("\n"):
                fixture_disagreements.append(tid)
            rc, out, err, dt, to = run_cmd([exe, latf, trcf] + queries, fx,
                                           TIMEOUT_LARGE)
            ok = (not to) and rc == 0 and err == "" and \
                 out.rstrip("\n") == oracle_exp.rstrip("\n")
            cat.record(tid, ok, "judged vs validator oracle",
                       None if ok else "--- oracle expected ---\n%s--- actual ---\n%s" % (oracle_exp, out))
        except Exception as e:
            cat.record(tid, False, "harness error: %r" % e)
    if fixture_disagreements:
        cat.warns.append("community expected-output disagrees with oracle on: %s "
                         "(oracle+officials take precedence; NOT adopted)"
                         % ", ".join(fixture_disagreements))
    else:
        cat.warns.append("community expected outputs agree with oracle on all %d sampled cases"
                         % len(cases))
    return cat


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--exe", default=os.path.join(ROOT, "dflow_calc.exe"))
    ap.add_argument("--obj", default=os.path.join(ROOT, "dflow_calc.o"))
    ap.add_argument("--quick", action="store_true")
    args = ap.parse_args()
    args.exe = os.path.abspath(args.exe)
    args.obj = os.path.abspath(args.obj)

    os.makedirs(RESULTS_DIR, exist_ok=True)

    ok, detail, mhash = verify_manifest()
    print("manifest: %s (%s) hash=%s" % ("OK" if ok else "VIOLATED", detail, mhash))
    if not ok:
        print("ABORT: frozen test suite integrity check failed")
        sys.exit(2)
    if not os.path.exists(args.exe):
        print("ABORT: product executable not found: %s" % args.exe)
        sys.exit(2)
    if not os.path.exists(args.obj):
        print("ABORT: product object not found: %s" % args.obj)
        sys.exit(2)

    cats = []
    cats.append(run_official(args.exe))
    cats.append(run_deterministic(args.exe))
    cats.append(build_and_run_harness(args.obj))
    cs, cl = run_random(args.exe, args.quick)
    cats += [cs, cl]
    cats.append(run_stress(args.exe))
    cats.append(run_community(args.exe, args.quick))

    overall = all(c.failed == 0 for c in cats if c.gating)
    res = {
        "overall": "PASS" if overall else "FAIL",
        "manifest_hash": mhash,
        "quick_mode": args.quick,
        "categories": [{
            "name": c.name, "gating": c.gating, "passed": c.passed,
            "failed": c.failed, "warns": c.warns,
            "failures": c.failures[:50],
        } for c in cats],
    }
    with open(os.path.join(RESULTS_DIR, "results.json"), "w",
              encoding="utf-8", newline="\n") as f:
        json.dump(res, f, indent=2)

    lines = ["# HW3 validation summary (%s)" % time.strftime("%Y-%m-%d %H:%M"),
             "", "Overall (gating categories): **%s**" % res["overall"],
             "Manifest hash: `%s`" % mhash, "",
             "| category | gating | passed | failed |",
             "|---|---|---|---|"]
    for c in cats:
        lines.append("| %s | %s | %d | %d |"
                     % (c.name, "yes" if c.gating else "no", c.passed, c.failed))
    lines.append("")
    for c in cats:
        for w in c.warns:
            lines.append("- WARN/%s: %s" % (c.name, w))
        for fdesc in c.failures[:20]:
            lines.append("- FAIL/%s: %s (%s)" % (c.name, fdesc["id"], fdesc["reason"]))
    with open(os.path.join(VAL, "public", "validation_summary.md"), "w",
              encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")

    print("\n".join(lines))
    sys.exit(0 if overall else 1)


if __name__ == "__main__":
    main()
