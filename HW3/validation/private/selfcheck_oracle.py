#!/usr/bin/env python3
"""Oracle self-check BEFORE freezing:
1) reproduce examples/opcode1-example1.out and opcode1-example2.out exactly
   (minus the leading '#' comment line, LF-normalized);
2) reproduce the contract's conceptual LOAD/ADDI/LOAD/MUL example
   (program depth 8) after translating it into numeric trace form.
Exits nonzero on any mismatch. Prints PASS/FAIL evidence lines.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oracle

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
EX = os.path.join(ROOT, "examples")

fails = 0


def check(name, ok, detail=""):
    global fails
    print(("PASS " if ok else "FAIL ") + name + ((" :: " + detail) if detail else ""))
    if not ok:
        fails += 1


def read(p):
    with open(p, "rb") as f:
        return f.read().decode("ascii").replace("\r\n", "\n")


# --- official examples -----------------------------------------------------
lat_text = read(os.path.join(EX, "opcode1.dat"))
latencies = oracle.parse_latency_file(lat_text)
num_ops = len(lat_text.rstrip("\n").split("\n"))

official = [
    ("example1.in", "opcode1-example1.out", ["p0", "p3", "p5", "p7", "p9", "d3", "d9"]),
    ("example2.in", "opcode1-example2.out", ["p0", "p10", "p14", "d4", "d14"]),
]

for trc_name, out_name, queries in official:
    trace = oracle.parse_trace_file(read(os.path.join(EX, trc_name)))
    got = oracle.expected_cli_output("opcode1.dat", trc_name, num_ops, trace, latencies, queries)
    exp_lines = read(os.path.join(EX, out_name)).split("\n")
    assert exp_lines[0].startswith("#")
    exp = "\n".join(exp_lines[1:])
    if not exp.endswith("\n"):
        exp += ""  # keep as-is; compare normalized below
    ok = got.rstrip("\n") == exp.rstrip("\n")
    check("official/" + out_name, ok,
          "" if ok else "oracle output differs:\n--- oracle ---\n%s--- official ---\n%s" % (got, exp))

# --- conceptual example (contract section 2) --------------------------------
# LOAD R4<-[R2]; ADDI R2<-R2+64; LOAD R5<-[R2]; MUL R3<-R4,R5
# latencies: ADDI=1 (op0), MUL=2 (op1), LOAD=5 (op2)
lat_c = [1, 2, 5]
trace_c = [
    (2, 4, 2, 2),   # LOAD  R4 <- [R2]      (both sources = address reg R2)
    (0, 2, 2, 2),   # ADDI  R2 <- R2 + 64   (immediate has no register)
    (2, 5, 2, 2),   # LOAD  R5 <- [R2]      (depends on ADDI via R2)
    (1, 3, 4, 5),   # MUL   R3 <- R4, R5
]
r = oracle.analyze(lat_c, trace_c)
check("conceptual/prog_depth==8", r["prog_depth"] == 8, "got %d" % r["prog_depth"])
check("conceptual/load2_depends_on_addi", r["deps"][2] == (1, 1), "got %s" % (r["deps"][2],))
check("conceptual/mul_deps==loads", r["deps"][3] == (0, 2), "got %s" % (r["deps"][3],))
check("conceptual/load1_no_mem_dep_entry_only", r["deps"][0] == (-1, -1) and r["depths"][0] == 0,
      "got %s depth %d" % (r["deps"][0], r["depths"][0]))
check("conceptual/mul_depth==6", r["depths"][3] == 6, "got %d" % r["depths"][3])

print("SELFCHECK_TOTAL fails=%d" % fails)
sys.exit(1 if fails else 0)
