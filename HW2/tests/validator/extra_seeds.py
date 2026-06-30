#!/usr/bin/env python3
"""Extra multi-seed differential stress, balanced wr-alloc. Writes results to
_extra_seeds.txt (safe location, never under Temp)."""
import os, random, subprocess, sys, importlib.util

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import oracle
PROJ = os.path.abspath(os.path.join(HERE, "..", ".."))
BIN = os.path.join(PROJ, "cacheSim.exe")
spec = importlib.util.spec_from_file_location("rv", os.path.join(HERE, "run_validation.py"))
rv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rv)


def run(seed, n):
    rng = random.Random(seed)
    tmp = os.path.join(HERE, "_rand2.trace")
    passed = total = 0
    first = None
    for t in range(n):
        cfg = rv.rand_cfg(rng)
        cfg["wr_alloc"] = t % 2  # balance both policies
        nn = rng.randint(4, 60)
        txt = rv.rand_trace(rng, cfg["bsize"], nn)
        with open(tmp, "w") as f:
            f.write(txt)
        flags = rv.flags_from_cfg(cfg)
        p = subprocess.run([BIN, tmp] + [str(x) for x in flags],
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=HERE)
        actual = p.stdout.replace(b"\r", b"").decode()
        exp = oracle.run_trace(tmp, oracle.parse_args([tmp] + flags)[1]) + "\n"
        total += 1
        if actual == exp:
            passed += 1
        elif first is None:
            first = (cfg, txt, flags, exp, actual)
    if os.path.exists(tmp):
        os.remove(tmp)
    return passed, total, first


def main():
    out = []
    grand_p = grand_t = 0
    for s in (42, 99999, 271828):
        p, t, first = run(s, 700)
        grand_p += p
        grand_t += t
        out.append("seed={}: {}/{} passed".format(s, p, t))
        if first:
            cfg, txt, flags, exp, act = first
            out.append("  FAIL flags: " + " ".join(str(x) for x in flags))
            out.append("  trace: " + repr(txt))
            out.append("  expected: " + repr(exp) + "  actual: " + repr(act))
    out.append("TOTAL extra: {}/{} passed".format(grand_p, grand_t))
    text = "\n".join(out)
    with open(os.path.join(HERE, "_extra_seeds.txt"), "w") as f:
        f.write(text + "\n")
    print(text)
    sys.exit(0 if grand_p == grand_t else 1)


if __name__ == "__main__":
    main()
