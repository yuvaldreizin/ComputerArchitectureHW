"""
Black-box validator for the HW1 branch predictor.

Drives the compiled implementation (bp_main.exe) as an opaque executable:
one process per test case. Compares every printed prediction (taken + dst)
and the final stats (flush_num, br_num, size) against the independent
oracle in oracle.py. Includes deterministic targeted tests and randomized
tests across many legal configurations.
"""
import os
import random
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from oracle import Oracle, SHARE_NONE, SHARE_LSB, SHARE_MID  # noqa: E402

EXE = os.path.join(ROOT, "bp_main.exe")
HIST_MODE = {True: "global_history", False: "local_history"}
TABLE_MODE = {True: "global_tables", False: "local_tables"}
SHARE_MODE = {SHARE_NONE: "not_using_share", SHARE_LSB: "using_share_lsb",
              SHARE_MID: "using_share_mid"}

OUT_RE = re.compile(r"^0x([0-9a-fA-F]+)\s+([TN])\s+0x([0-9a-fA-F]+)\s*$")
STAT_RE = re.compile(r"flush_num:\s*(\d+),\s*br_num:\s*(\d+),\s*size:\s*(\d+)b")


def write_trace(path, cfg, trace):
    btb, hist, tag, fsm, gh, gt, sh = cfg
    with open(path, "w") as f:
        f.write("%d %d %d %d %s %s %s\n" % (
            btb, hist, tag, fsm, HIST_MODE[gh], TABLE_MODE[gt], SHARE_MODE[sh]))
        for pc, taken, target in trace:
            f.write("0x%x %s 0x%x\n" % (pc, "T" if taken else "N", target))


def run_impl(path):
    res = subprocess.run([EXE, path], capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError("exe failed rc=%d stderr=%s" % (res.returncode, res.stderr))
    preds, stats = [], None
    for line in res.stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        m = STAT_RE.search(line)
        if m:
            stats = (int(m.group(1)), int(m.group(2)), int(m.group(3)))
            continue
        m = OUT_RE.match(line)
        if m:
            preds.append((m.group(2) == "T", int(m.group(3), 16)))
    return preds, stats


def run_oracle(cfg, trace):
    btb, hist, tag, fsm, gh, gt, sh = cfg
    orc = Oracle(btb, hist, tag, fsm, gh, gt, sh)
    preds = []
    for pc, taken, target in trace:
        ptk, pdst = orc.predict(pc)
        preds.append((ptk, pdst))
        orc.update(pc, target, taken, pdst)
    return preds, orc.stats()


def check(name, cfg, trace, failures, tmpdir):
    path = os.path.join(tmpdir, "t.trc")
    write_trace(path, cfg, trace)
    imp_preds, imp_stats = run_impl(path)
    orc_preds, orc_stats = run_oracle(cfg, trace)

    if len(imp_preds) != len(orc_preds):
        failures.append((name, cfg, trace, "pred count %d vs %d" %
                         (len(imp_preds), len(orc_preds))))
        return False
    for i, (a, b) in enumerate(zip(imp_preds, orc_preds)):
        if a != b:
            failures.append((name, cfg, trace,
                             "line %d: impl %s oracle %s" % (i, a, b)))
            return False
    if imp_stats != orc_stats:
        failures.append((name, cfg, trace,
                         "stats impl %s oracle %s" % (imp_stats, orc_stats)))
        return False
    return True


# ---------------------------------------------------------------------------
# Deterministic targeted cases
# ---------------------------------------------------------------------------
def deterministic_cases():
    cases = []
    A = 0x1000  # aligned base

    # 1. cold miss NT then T (flush only on the T)
    cases.append(("cold_miss_nt_t", (4, 2, 8, 1, True, True, SHARE_NONE),
                  [(A, False, A + 0x400), (A, True, A + 0x400)]))

    # 2. all initial FSM states
    for fsm in (0, 1, 2, 3):
        cases.append(("fsm_init_%d" % fsm, (4, 2, 8, fsm, True, True, SHARE_NONE),
                      [(A, True, A + 0x80)] * 4 + [(A, False, A + 0x80)] * 4))

    # 3. saturating transitions (lots of takens then not-takens)
    cases.append(("saturate", (2, 3, 6, 0, True, True, SHARE_NONE),
                  [(A, True, A + 0x40)] * 8 + [(A, False, A + 0x40)] * 8))

    # 4. btbSize 1 (index always 0)
    cases.append(("btb1", (1, 4, 10, 2, False, False, SHARE_NONE),
                  [(A, True, A + 0x40), (A + 8, False, A + 0x44),
                   (A, True, A + 0x40), (A + 8, True, A + 0x44)]))

    # 5. every legal btbSize
    for btb in (1, 2, 4, 8, 16, 32):
        tr = [((A + 4 * k), (k % 2 == 0), A + 0x300 + 4 * k) for k in range(20)]
        cases.append(("btbsize_%d" % btb, (btb, 3, 5, 1, True, True, SHARE_NONE), tr))

    # 6. historySize 1 and 8
    for h in (1, 8):
        tr = [(A, k % 3 != 0, A + 0x40) for k in range(30)]
        cases.append(("hist_%d" % h, (4, h, 8, 1, True, True, SHARE_NONE), tr))

    # 7. tagSize 0 (different PCs same index alias as a hit, no reset)
    #    A and A+0x40 -> btb=4 index uses bits[2:3]; choose same index, diff high bits
    p1, p2 = 0x1000, 0x2000  # both index 0 for btb=4 (bits 2:3 == 0)
    cases.append(("tag0_alias", (4, 2, 0, 0, False, False, SHARE_NONE),
                  [(p1, True, 0x9000), (p2, True, 0x9000),
                   (p1, True, 0x9000), (p2, True, 0x9000)]))

    # 8. tagSize maximum for btb=4 -> 30 - 2 = 28
    cases.append(("tag_max_btb4", (4, 2, 28, 1, True, True, SHARE_NONE),
                  [(A, True, A + 0x40), (A, False, A + 0x40), (A, True, A + 0x40)]))
    #    tagSize max for btb=1 -> 30
    cases.append(("tag_max_btb1", (1, 2, 30, 1, True, True, SHARE_NONE),
                  [(A, True, A + 0x40), (A, True, A + 0x40)]))
    #    tagSize max for btb=32 -> 30 - 5 = 25
    cases.append(("tag_max_btb32", (32, 2, 25, 1, True, True, SHARE_NONE),
                  [(A, True, A + 0x40), (A, True, A + 0x40)]))

    # 9. all hist/table combinations
    for gh in (True, False):
        for gt in (True, False):
            tr = [(A + 4 * (k % 4), k % 2 == 0, A + 0x500 + 4 * (k % 4))
                  for k in range(40)]
            cases.append(("combo_gh%d_gt%d" % (gh, gt),
                          (4, 3, 6, 1, gh, gt, SHARE_NONE), tr))

    # 10. share modes (global table)
    for sh in (SHARE_NONE, SHARE_LSB, SHARE_MID):
        tr = [(A + 4 * (k % 8), k % 3 == 0, A + 0x600) for k in range(40)]
        cases.append(("share_%d" % sh, (8, 4, 8, 1, True, True, sh), tr))
        # share with local history + global table
        cases.append(("share_localhist_%d" % sh, (8, 4, 8, 1, False, True, sh), tr))

    # 11. share ignored for local tables (we still pass a share token)
    for sh in (SHARE_LSB, SHARE_MID):
        tr = [(A + 4 * (k % 4), k % 2 == 0, A + 0x40) for k in range(20)]
        cases.append(("share_ignored_localtbl_%d" % sh,
                      (4, 3, 6, 1, True, False, sh), tr))

    # 12. replacement: same index different tag -> reset local state
    #     btb=2 index = (pc>>2)&1. Pick pcs with same index, different tag bits.
    q1 = 0x1000  # index 0
    q2 = 0x1010  # index 0 too? (0x1010>>2)&1 = (0x404)&1 = 0 -> same index, tag differs
    cases.append(("replace_localhist", (2, 3, 8, 0, False, True, SHARE_NONE),
                  [(q1, True, 0x8000), (q1, True, 0x8000), (q1, True, 0x8000),
                   (q2, True, 0x9000), (q1, True, 0x8000)]))
    cases.append(("replace_localtbl", (2, 3, 8, 0, True, False, SHARE_NONE),
                  [(q1, True, 0x8000), (q1, True, 0x8000), (q1, True, 0x8000),
                   (q2, True, 0x9000), (q1, True, 0x8000)]))

    # 13. global history/table NOT reset on replacement
    cases.append(("global_no_reset", (2, 3, 8, 1, True, True, SHARE_NONE),
                  [(q1, True, 0x8000), (q1, True, 0x8000),
                   (q2, False, 0x9000), (q1, True, 0x8000)]))

    # 14. target change causes target-mismatch flush
    cases.append(("target_change", (4, 2, 8, 3, True, True, SHARE_NONE),
                  [(A, True, A + 0x40), (A, True, A + 0x40),
                   (A, True, A + 0x80), (A, True, A + 0x80)]))

    # 15. predicted NT, actual T (flush); predicted T actual NT (flush)
    cases.append(("dir_flushes", (4, 2, 8, 1, True, True, SHARE_NONE),
                  [(A, True, A + 0x40), (A, True, A + 0x40), (A, True, A + 0x40),
                   (A, False, A + 0x40), (A, False, A + 0x40)]))

    return cases


# ---------------------------------------------------------------------------
# Randomized cases
# ---------------------------------------------------------------------------
def random_case(rng, idx):
    btb = rng.choice([1, 2, 4, 8, 16, 32])
    hist = rng.randint(1, 8)
    max_tag = 30 - (btb.bit_length() - 1)  # 30 - log2(btb)
    tag = rng.randint(0, max_tag)
    fsm = rng.randint(0, 3)
    gh = rng.choice([True, False])
    gt = rng.choice([True, False])
    sh = rng.choice([SHARE_NONE, SHARE_LSB, SHARE_MID]) if gt else SHARE_NONE
    cfg = (btb, hist, tag, fsm, gh, gt, sh)

    # Small pool of PCs so collisions/replacements happen often.
    pool = []
    nbranch = rng.randint(1, 8)
    for _ in range(nbranch):
        # word-aligned-ish, kept in low range to stay within strtol/positive int32
        pc = rng.randint(0, 0x1FFFFF) * 4
        pool.append(pc)
    ntrace = rng.randint(1, 60)
    trace = []
    for _ in range(ntrace):
        pc = rng.choice(pool)
        taken = rng.random() < 0.6
        target = rng.randint(0, 0x1FFFFFF) * 4
        trace.append((pc, taken, target))
    return ("rand_%d" % idx, cfg, trace)


def main():
    if not os.path.exists(EXE):
        print("ERROR: %s not found. Build first." % EXE)
        return 1

    failures = []
    tmpdir = tempfile.mkdtemp(prefix="bpval_")

    det = deterministic_cases()
    det_pass = 0
    for name, cfg, trace in det:
        if check(name, cfg, trace, failures, tmpdir):
            det_pass += 1

    # Randomized
    seed = 20260601
    rng = random.Random(seed)
    NRAND = int(os.environ.get("BP_NRAND", "1500"))
    rand_pass = 0
    for i in range(NRAND):
        name, cfg, trace = random_case(rng, i)
        if check(name, cfg, trace, failures, tmpdir):
            rand_pass += 1

    print("=" * 60)
    print("Deterministic: %d/%d passed" % (det_pass, len(det)))
    print("Randomized:    %d/%d passed (seed=%d)" % (rand_pass, NRAND, seed))
    print("=" * 60)
    if failures:
        print("FAILURES (showing up to 10):")
        for f in failures[:10]:
            name, cfg, trace, why = f
            print("  [%s] cfg=%s" % (name, cfg))
            print("     why: %s" % why)
            print("     trace: %s" % trace[:12])
        print("VERDICT: FAIL (%d failures)" % len(failures))
        return 1
    print("VERDICT: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
