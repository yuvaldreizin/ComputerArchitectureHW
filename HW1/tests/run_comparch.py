"""
Run MY implementation against the community CompArchTests HW1 suite.

- Directories that ship reference *.out: diff implementation output exactly.
- Directories with only *.trc: cross-check implementation vs the independent
  oracle (oracle.py) so those traces/configs are still validated.
"""
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from oracle import Oracle  # noqa: E402

ROOT = os.path.dirname(HERE)
BASE = os.path.join(ROOT, "_comparchtests", "HW1", "CompArch-hw1")
EXE = os.path.join(BASE, os.environ.get("BP_EXE", "bp_api_test.exe"))

HM = {"global_history": True, "local_history": False}
TM = {"global_tables": True, "local_tables": False}
SM = {"not_using_share": 0, "using_share_lsb": 1, "using_share_mid": 2}

OUT_RE = re.compile(r"^0x([0-9a-fA-F]+)\s+([TN])\s+0x([0-9a-fA-F]+)\s*$")
STAT_RE = re.compile(r"flush_num:\s*(\d+),\s*br_num:\s*(\d+),\s*size:\s*(\d+)b")


def norm(text):
    return [ln.rstrip() for ln in text.replace("\r\n", "\n").split("\n") if ln.strip() != ""]


def run_exe(trc):
    res = subprocess.run([EXE, trc], capture_output=True, text=True)
    return res.returncode, res.stdout, res.stderr


def oracle_output(trc):
    """Reproduce bp_main's printed output using the oracle (for ref-less dirs)."""
    with open(trc, "r") as f:
        lines = [l for l in f.read().replace("\r\n", "\n").split("\n")]
    cfg = lines[0].split()
    orc = Oracle(int(cfg[0], 0), int(cfg[1], 0), int(cfg[2], 0), int(cfg[3], 0),
                 HM[cfg[4]], TM[cfg[5]], SM[cfg[6]])
    out = []
    for ln in lines[1:]:
        if ln.strip() == "":
            continue
        parts = ln.split()
        if len(parts) < 3:
            continue
        pc = int(parts[0], 0)
        taken = (parts[1] == "T")
        target = int(parts[2], 0)
        tk, dst = orc.predict(pc)
        out.append("0x%x %s 0x%x" % (pc, "T" if tk else "N", dst))
        orc.update(pc, target, taken, dst)
    fl, br, sz = orc.stats()
    out.append("flush_num: %d, br_num: %d, size: %db" % (fl, br, sz))
    return out


def diff_dir_with_refs(name, d):
    trcs = sorted(f for f in os.listdir(d) if f.endswith(".trc"))
    npass = nfail = nskip = 0
    fails = []
    for t in trcs:
        out = os.path.join(d, t[:-4] + ".out")
        trc = os.path.join(d, t)
        if not os.path.exists(out):
            nskip += 1
            continue
        rc, stdout, stderr = run_exe(trc)
        if rc != 0:
            fails.append((t, "exe rc=%d %s" % (rc, stderr.strip()[:120])))
            nfail += 1
            continue
        got = norm(stdout)
        with open(out, "r") as f:
            exp = norm(f.read())
        if got == exp:
            npass += 1
        else:
            nfail += 1
            # find first differing line
            why = "len %d vs %d" % (len(got), len(exp))
            for i in range(min(len(got), len(exp))):
                if got[i] != exp[i]:
                    why = "line %d: got '%s' exp '%s'" % (i, got[i], exp[i])
                    break
            fails.append((t, why))
    print("[%s] ref-diff: %d pass, %d fail, %d no-ref-skip (of %d trc)" %
          (name, npass, nfail, nskip, len(trcs)))
    for t, why in fails[:8]:
        print("    FAIL %s: %s" % (t, why))
    return npass, nfail, fails


def crosscheck_dir(name, d):
    trcs = sorted(f for f in os.listdir(d) if f.endswith(".trc"))
    npass = nfail = 0
    fails = []
    for t in trcs:
        trc = os.path.join(d, t)
        rc, stdout, stderr = run_exe(trc)
        if rc != 0:
            fails.append((t, "exe rc=%d %s" % (rc, stderr.strip()[:120])))
            nfail += 1
            continue
        got = norm(stdout)
        try:
            exp = oracle_output(trc)
        except Exception as e:
            fails.append((t, "oracle error %s" % e))
            nfail += 1
            continue
        if got == exp:
            npass += 1
        else:
            nfail += 1
            why = "len %d vs %d" % (len(got), len(exp))
            for i in range(min(len(got), len(exp))):
                if got[i] != exp[i]:
                    why = "line %d: got '%s' oracle '%s'" % (i, got[i], exp[i])
                    break
            fails.append((t, why))
    print("[%s] oracle-crosscheck: %d pass, %d fail (of %d trc)" %
          (name, npass, nfail, len(trcs)))
    for t, why in fails[:8]:
        print("    FAIL %s: %s" % (t, why))
    return npass, nfail, fails


def main():
    ref_dirs = [
        ("tests", os.path.join(BASE, "tests")),
        ("tests_itai_idan_CA", os.path.join(BASE, "tests_itai_idan_CA")),
        ("input_examples", os.path.join(BASE, "input_examples")),
    ]
    xcheck_dirs = [
        ("new_TESTS_HW1", os.path.join(BASE, "new_TESTS_HW1")),
        ("150_tests/CompArchHw1Tests",
         os.path.join(BASE, "our_tests", "150_tests", "CompArchHw1Tests")),
        ("150_tests/tests",
         os.path.join(BASE, "our_tests", "150_tests", "tests")),
    ]

    total_pass = total_fail = 0
    all_fail_dirs = []
    print("=== Directories WITH reference .out (exact diff) ===")
    for name, d in ref_dirs:
        if not os.path.isdir(d):
            print("[%s] missing" % name)
            continue
        p, f, fails = diff_dir_with_refs(name, d)
        total_pass += p
        total_fail += f
        if f:
            all_fail_dirs.append((name, fails))

    print("\n=== Directories WITHOUT reference .out (oracle cross-check) ===")
    for name, d in xcheck_dirs:
        if not os.path.isdir(d):
            print("[%s] missing" % name)
            continue
        p, f, fails = crosscheck_dir(name, d)
        total_pass += p
        total_fail += f
        if f:
            all_fail_dirs.append((name, fails))

    print("\n" + "=" * 60)
    print("TOTAL: %d pass, %d fail" % (total_pass, total_fail))
    print("VERDICT:", "PASS" if total_fail == 0 else "FAIL")
    return 0 if total_fail == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
