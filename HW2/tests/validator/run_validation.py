#!/usr/bin/env python3
"""
Blind black-box validation runner for HW2 cacheSim.

Three categories:
  1. Official examples: binary vs example{n}_output (CR-stripped exact bytes);
     and oracle vs the same expected outputs.
  2. Deterministic hand tests A-G from spec section 9 + formatting/newline test.
  3. Randomized differential tests: binary vs independent oracle.

The binary is treated as an opaque black box: ./cacheSim.exe <trace> <flags...>.
On Windows the binary's stdout is CRLF; we strip '\r' before comparing and then
require an EXACT byte match including the single trailing '\n', exactly one line,
no extra characters.
"""
import os
import random
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.abspath(os.path.join(HERE, "..", ".."))
EXAMPLES = os.path.join(PROJ, "examples")
TRACES = os.path.join(HERE, "traces")
BIN = os.path.join(PROJ, "cacheSim.exe")

sys.path.insert(0, HERE)
import oracle  # noqa: E402

SEED = 1234567


def run_binary_raw(tracefile, flags, cwd):
    """Run the binary, return raw stdout bytes (NOT modified)."""
    cmd = [BIN, tracefile] + [str(x) for x in flags]
    p = subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE,
                       stderr=subprocess.PIPE)
    return p.stdout, p.stderr, p.returncode


def binary_line(tracefile, flags, cwd):
    """Run binary; CR-strip; return the decoded text (with trailing \n kept)."""
    out, _err, _rc = run_binary_raw(tracefile, flags, cwd)
    text = out.replace(b"\r", b"")
    return text.decode("utf-8", errors="replace")


def flags_from_cfg(cfg):
    return [
        "--mem-cyc", cfg["mem_cyc"],
        "--bsize", cfg["bsize"],
        "--wr-alloc", cfg["wr_alloc"],
        "--l1-size", cfg["l1_size"],
        "--l1-assoc", cfg["l1_assoc"],
        "--l1-cyc", cfg["l1_cyc"],
        "--l2-size", cfg["l2_size"],
        "--l2-assoc", cfg["l2_assoc"],
        "--l2-cyc", cfg["l2_cyc"],
    ]


class Results:
    def __init__(self):
        self.lines = []
        self.fail_records = []  # list of dicts

    def log(self, s):
        self.lines.append(s)
        print(s)

    def fail(self, **kw):
        self.fail_records.append(kw)


# --------------------------------------------------------------------------
# Category 1: official examples
# --------------------------------------------------------------------------

def category_examples(R):
    R.log("\n## Category 1: Official examples (exact CR-stripped bytes)\n")
    examples = [
        ("example1", ["--mem-cyc", "100", "--bsize", "3", "--wr-alloc", "1",
                      "--l1-size", "4", "--l1-assoc", "1", "--l1-cyc", "1",
                      "--l2-size", "6", "--l2-assoc", "0", "--l2-cyc", "5"]),
        ("example2", ["--mem-cyc", "50", "--bsize", "4", "--wr-alloc", "1",
                      "--l1-size", "6", "--l1-assoc", "1", "--l1-cyc", "2",
                      "--l2-size", "8", "--l2-assoc", "2", "--l2-cyc", "4"]),
        ("example3", ["--mem-cyc", "10", "--bsize", "2", "--wr-alloc", "1",
                      "--l1-size", "4", "--l1-assoc", "1", "--l1-cyc", "1",
                      "--l2-size", "4", "--l2-assoc", "2", "--l2-cyc", "5"]),
    ]
    passed = 0
    total = 0
    for name, flags in examples:
        trace = name + "_trace"
        with open(os.path.join(EXAMPLES, name + "_output"), "rb") as f:
            expected = f.read().replace(b"\r", b"").decode()
        # ensure expected ends with single newline
        if not expected.endswith("\n"):
            expected += "\n"
        raw, err, rc = run_binary_raw(trace, flags, EXAMPLES)
        actual = raw.replace(b"\r", b"").decode("utf-8", errors="replace")

        # binary vs expected file
        total += 1
        ok_bin = (actual == expected)
        # exactly one line check
        one_line = (actual.count("\n") == 1 and actual.endswith("\n"))
        if ok_bin and one_line:
            passed += 1
            R.log("  [PASS] binary {} -> {}".format(name, actual.strip()))
        else:
            R.log("  [FAIL] binary {}".format(name))
            R.log("         expected={!r} actual={!r} rc={} stderr={!r}".format(
                expected, actual, rc, err))
            R.fail(case="example-binary-" + name,
                   command="./cacheSim.exe {} {}".format(trace, " ".join(flags)),
                   expected=expected.strip(), actual=actual.strip(),
                   spec="sec 5 output / examples")

        # oracle vs expected file
        total += 1
        orc = oracle.run_trace(os.path.join(EXAMPLES, trace),
                               oracle.parse_args([trace] + flags)[1]) + "\n"
        if orc == expected:
            passed += 1
            R.log("  [PASS] oracle {} -> {}".format(name, orc.strip()))
        else:
            R.log("  [FAIL] oracle {} expected={!r} actual={!r}".format(
                name, expected, orc))
            R.fail(case="example-oracle-" + name,
                   command="oracle {} {}".format(trace, " ".join(flags)),
                   expected=expected.strip(), actual=orc.strip(),
                   spec="oracle self-check vs examples")
    R.log("\n  Category 1 result: {}/{} passed".format(passed, total))
    return passed, total


# --------------------------------------------------------------------------
# Category 2: deterministic A-G + formatting
# --------------------------------------------------------------------------

def category_deterministic(R):
    R.log("\n## Category 2: Deterministic hand tests A-G (spec sec 9)\n")
    # common tail config helpers
    # A/B/C: --mem-cyc 10 --bsize 2 --wr-alloc 1 --l1-size 2 --l1-assoc 0
    #        --l1-cyc 1 --l2-size 3 --l2-assoc 0 --l2-cyc 2
    cfgABC = ["--mem-cyc", "10", "--bsize", "2", "--wr-alloc", "1",
              "--l1-size", "2", "--l1-assoc", "0", "--l1-cyc", "1",
              "--l2-size", "3", "--l2-assoc", "0", "--l2-cyc", "2"]
    cfgD = list(cfgABC)  # same as A, wr-alloc 1
    cfgE = ["--mem-cyc", "10", "--bsize", "2", "--wr-alloc", "0",
            "--l1-size", "2", "--l1-assoc", "0", "--l1-cyc", "1",
            "--l2-size", "3", "--l2-assoc", "0", "--l2-cyc", "2"]
    cfgF = list(cfgABC)  # same as A, wr-alloc 1
    cfgG = ["--mem-cyc", "10", "--bsize", "2", "--wr-alloc", "1",
            "--l1-size", "3", "--l1-assoc", "1", "--l1-cyc", "1",
            "--l2-size", "5", "--l2-assoc", "2", "--l2-cyc", "2"]

    cases = [
        ("A", "A.trace", cfgABC, "L1miss=1.000 L2miss=1.000 AccTimeAvg=13.000"),
        ("B", "B.trace", cfgABC, "L1miss=0.333 L2miss=1.000 AccTimeAvg=5.000"),
        ("C", "C.trace", cfgABC, "L1miss=1.000 L2miss=0.667 AccTimeAvg=9.667"),
        ("D", "D.trace", cfgD,   "L1miss=0.500 L2miss=1.000 AccTimeAvg=7.000"),
        ("E", "E.trace", cfgE,   "L1miss=1.000 L2miss=1.000 AccTimeAvg=13.000"),
        ("F", "F.trace", cfgF,   "L1miss=1.000 L2miss=1.000 AccTimeAvg=13.000"),
        ("G", "G.trace", cfgG,   "L1miss=0.800 L2miss=0.750 AccTimeAvg=8.600"),
    ]
    passed = 0
    total = 0
    for name, tracefn, flags, expected_line in cases:
        tracepath = os.path.join(TRACES, tracefn)
        expected = expected_line + "\n"
        # binary
        raw, err, rc = run_binary_raw(tracepath, flags, TRACES)
        actual = raw.replace(b"\r", b"").decode("utf-8", errors="replace")
        # oracle (cross-check; spec value is the authority)
        orc = oracle.run_trace(tracepath,
                               oracle.parse_args([tracepath] + flags)[1]) + "\n"

        total += 1
        ok = (actual == expected)
        one_line = (actual.count("\n") == 1 and actual.endswith("\n"))
        oracle_ok = (orc == expected)
        if ok and one_line:
            passed += 1
            note = "" if oracle_ok else "  (NOTE: oracle disagrees: {})".format(orc.strip())
            R.log("  [PASS] {}  binary={}{}".format(name, actual.strip(), note))
        else:
            R.log("  [FAIL] {}".format(name))
            R.log("         cmd: ./cacheSim.exe {} {}".format(tracefn, " ".join(flags)))
            R.log("         expected={!r} actual={!r} oracle={!r} rc={} stderr={!r}".format(
                expected, actual, orc, rc, err))
            R.fail(case="deterministic-" + name,
                   command="./cacheSim.exe {} {}".format(tracefn, " ".join(flags)),
                   expected=expected.strip(), actual=actual.strip(),
                   spec="sec 9 case " + name)
    R.log("\n  A-G result: {}/{} passed".format(passed, total))

    # Formatting / newline exactness test
    R.log("\n  Formatting/newline exactness (case A bytes):")
    raw, err, rc = run_binary_raw(os.path.join(TRACES, "A.trace"), cfgABC, TRACES)
    fmt_ok = True
    reasons = []
    # 1. CR-stripped must equal exactly expected with single trailing \n
    stripped = raw.replace(b"\r", b"")
    exp = b"L1miss=1.000 L2miss=1.000 AccTimeAvg=13.000\n"
    if stripped != exp:
        fmt_ok = False
        reasons.append("CR-stripped bytes != expected: {!r}".format(stripped))
    # 2. exactly one newline, and it is the final char
    if stripped.count(b"\n") != 1:
        fmt_ok = False
        reasons.append("newline count != 1")
    if not stripped.endswith(b"\n"):
        fmt_ok = False
        reasons.append("no trailing newline")
    # 3. no stray content (no double spaces, exact field names, 3 decimals)
    text = stripped.decode().strip()
    import re
    pat = r"^L1miss=\d+\.\d{3} L2miss=\d+\.\d{3} AccTimeAvg=\d+\.\d{3}$"
    if not re.match(pat, text):
        fmt_ok = False
        reasons.append("does not match exact format regex: {!r}".format(text))
    # 4. stderr should be empty for a valid run
    if err:
        # stderr is allowed by spec for errors only; a valid run should be quiet.
        reasons.append("stderr non-empty (informational): {!r}".format(err))

    total += 1
    if fmt_ok:
        passed += 1
        R.log("  [PASS] formatting/newline exactness (bytes={!r})".format(raw))
    else:
        R.log("  [FAIL] formatting/newline exactness: {}".format("; ".join(reasons)))
        R.fail(case="formatting", command="./cacheSim.exe A.trace " + " ".join(cfgABC),
               expected=repr(exp), actual=repr(raw), spec="sec 5 formatting")

    R.log("\n  Category 2 result: {}/{} passed".format(passed, total))
    return passed, total


# --------------------------------------------------------------------------
# Category 3: randomized differential
# --------------------------------------------------------------------------

def rand_cfg(rng):
    """Generate a valid power-of-two config (logs).

    Constraints: bsize >= 2 (4-byte access aligned within block, blocks >= 4B),
    for each level: size - bsize - assoc >= 0 (numSets >= 1).
    Keep logs small.
    """
    bsize = rng.randint(2, 5)
    # L1
    l1_assoc = rng.randint(0, 3)
    l1_size = bsize + l1_assoc + rng.randint(0, 4)  # ensures size-bsize-assoc>=0
    # L2 must be >= L1 generally for sane inclusion, but spec doesn't strictly
    # require it; still, to keep inclusion well-defined and tests meaningful we
    # let L2 be at least as large as L1.
    l2_assoc = rng.randint(0, 4)
    l2_size = bsize + l2_assoc + rng.randint(0, 5)
    if l2_size < l1_size:
        l2_size = l1_size + rng.randint(0, 3)
    cfg = dict(
        mem_cyc=rng.randint(1, 200),
        bsize=bsize,
        wr_alloc=rng.choice([0, 1]),
        l1_size=l1_size,
        l1_assoc=l1_assoc,
        l1_cyc=rng.randint(1, 10),
        l2_size=l2_size,
        l2_assoc=l2_assoc,
        l2_cyc=rng.randint(1, 20),
    )
    return cfg


def rand_trace(rng, bsize, n):
    """Generate n accesses, 4-byte aligned addresses. To force collisions we
    keep the address space small relative to cache geometry."""
    lines = []
    # small set of block addresses so sets actually fill and evict
    max_block = rng.choice([4, 8, 16, 32, 64])
    for _ in range(n):
        op = rng.choice(["r", "w"])
        block = rng.randint(0, max_block - 1)
        # address = block * blockBytes + (aligned offset within block)
        block_bytes = 1 << bsize
        # 4-byte aligned offset within the block
        max_word = max(1, block_bytes // 4)
        word = rng.randint(0, max_word - 1)
        addr = (block << bsize) + word * 4
        lines.append("{} 0x{:08x}".format(op, addr))
    return "\n".join(lines) + "\n"


def category_random(R, num_tests=300):
    R.log("\n## Category 3: Randomized differential (binary vs oracle)\n")
    R.log("  seed = {}".format(SEED))
    R.log("  num_tests = {}".format(num_tests))
    rng = random.Random(SEED)
    tmp_trace = os.path.join(HERE, "_rand.trace")
    passed = 0
    total = 0
    first_fail = None
    for t in range(num_tests):
        cfg = rand_cfg(rng)
        n = rng.randint(4, 40)
        trace_text = rand_trace(rng, cfg["bsize"], n)
        with open(tmp_trace, "w") as f:
            f.write(trace_text)
        flags = flags_from_cfg(cfg)
        raw, err, rc = run_binary_raw(tmp_trace, flags, HERE)
        actual = raw.replace(b"\r", b"").decode("utf-8", errors="replace")
        expected = oracle.run_trace(tmp_trace,
                                    oracle.parse_args([tmp_trace] + flags)[1]) + "\n"
        total += 1
        if actual == expected:
            passed += 1
        else:
            if first_fail is None:
                first_fail = (cfg, trace_text, flags, expected, actual, rc, err)
            R.fail(case="random-#{}".format(t),
                   command="./cacheSim.exe <trace> " + " ".join(str(x) for x in flags),
                   expected=expected.strip(), actual=actual.strip(),
                   spec="differential vs oracle",
                   trace=trace_text, cfg=cfg)
    if first_fail is not None:
        cfg, trace_text, flags, expected, actual, rc, err = first_fail
        # persist the first failing trace for reproducibility
        with open(os.path.join(HERE, "first_random_failure.trace"), "w") as f:
            f.write(trace_text)
        R.log("\n  FIRST FAILING RANDOM CASE:")
        R.log("    flags: " + " ".join(str(x) for x in flags))
        R.log("    cfg: {}".format(cfg))
        R.log("    trace saved to first_random_failure.trace")
        R.log("    expected (oracle): {!r}".format(expected))
        R.log("    actual   (binary): {!r}".format(actual))
        R.log("    rc={} stderr={!r}".format(rc, err))
    else:
        if os.path.exists(tmp_trace):
            os.remove(tmp_trace)
    R.log("\n  Category 3 result: {}/{} passed".format(passed, total))
    return passed, total


# --------------------------------------------------------------------------

def main():
    R = Results()
    R.log("# HW2 cacheSim BLIND VALIDATION RUN")
    R.log("Binary: {}".format(BIN))
    R.log("Binary exists: {}".format(os.path.exists(BIN)))

    p1, t1 = category_examples(R)
    p2, t2 = category_deterministic(R)
    num = int(sys.argv[1]) if len(sys.argv) > 1 else 300
    p3, t3 = category_random(R, num)

    R.log("\n## SUMMARY")
    R.log("  Examples:      {}/{}".format(p1, t1))
    R.log("  Deterministic: {}/{}".format(p2, t2))
    R.log("  Randomized:    {}/{} (seed {})".format(p3, t3, SEED))
    all_pass = (p1 == t1 and p2 == t2 and p3 == t3)
    R.log("\n  VERDICT: {}".format("PASS" if all_pass else "FAIL"))

    # write a machine-readable summary for the report generator
    with open(os.path.join(HERE, "_run_log.txt"), "w") as f:
        f.write("\n".join(R.lines))
    import json
    with open(os.path.join(HERE, "_summary.json"), "w") as f:
        json.dump(dict(examples=[p1, t1], deterministic=[p2, t2],
                       randomized=[p3, t3], seed=SEED,
                       verdict="PASS" if all_pass else "FAIL",
                       failures=R.fail_records[:20]), f, indent=2)
    sys.exit(0 if all_pass else 1)


if __name__ == "__main__":
    main()
