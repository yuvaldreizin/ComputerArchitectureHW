#!/usr/bin/env python3
"""Deterministic (hand-designed) CLI test generator for HW3 validation.

Materializes tests under validation/private/tests/det/<name>/ with:
  lat.dat      latency file (one decimal per line)
  trace.in     trace file ("op dst src1 src2" per line)
  cmd.txt      query args (single line, space separated; may be empty)
  expected.out exact expected stdout (LF), built by the independent oracle

The runner invokes:  dflow_calc.exe lat.dat trace.in <queries>  with
cwd = the test directory, so the 'Reading ...' lines are deterministic.

Every expected output is derived from validation/private/oracle.py, which was
self-checked against the official examples BEFORE this generator was written.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import oracle

OUT = os.path.join(HERE, "tests", "det")


def q_all(n):
    return ["p%d" % i for i in range(n)] + ["d%d" % i for i in range(n)]


def large_trace(n=200000):
    """Formula-based large mixed trace (chains + forks + repeated writes)."""
    t = []
    for i in range(n):
        op = (i * 7) % 32
        if i % 7 == 0:
            dst = 0                    # frequent repeated writes to r0
        else:
            dst = (i * 13 + 5) % 32
        s1 = (i * 5 + 1) % 32
        s2 = (i * 11 + 2) % 32
        t.append((op, dst, s1, s2))
    return t


TESTS = []  # (name, lat, trace, queries)

TESTS.append(("det01_both_sources_entry", [3],
              [(0, 5, 1, 2)], ["p0", "d0"]))

TESTS.append(("det02_multiple_independent", [2, 4, 1],
              [(0, 1, 10, 11), (1, 2, 12, 13), (2, 3, 14, 15), (0, 4, 16, 17)],
              q_all(4)))

TESTS.append(("det03_simple_raw_chain", [3, 5],
              [(0, 1, 9, 9), (1, 2, 1, 1), (0, 3, 2, 2), (1, 4, 3, 3)],
              q_all(4)))

TESTS.append(("det04_two_producers_one_consumer", [2, 7, 1],
              [(0, 1, 8, 9), (1, 2, 10, 11), (2, 3, 1, 2)],
              q_all(3)))

TESTS.append(("det05_two_chains_weighted", [1, 4],
              [(0, 1, 20, 20), (0, 1, 1, 1), (0, 1, 1, 1),
               (1, 2, 21, 21), (1, 2, 2, 2)],
              q_all(5)))

TESTS.append(("det06_hops_vs_weight", [1, 10],
              [(0, 1, 25, 25), (0, 1, 1, 1), (0, 1, 1, 1), (0, 1, 1, 1),
               (1, 2, 26, 26), (0, 3, 1, 2)],
              q_all(6)))

TESTS.append(("det07_repeated_writes_latest_wins", [2, 3, 4],
              [(0, 7, 1, 1), (1, 7, 2, 2), (2, 9, 7, 7),
               (0, 7, 3, 3), (1, 8, 7, 7)],
              q_all(5)))

TESTS.append(("det08_dst_eq_src1", [5, 1],
              [(0, 4, 4, 9), (0, 4, 4, 9), (1, 6, 4, 5)],
              q_all(3)))

TESTS.append(("det09_dst_eq_src2", [5, 1],
              [(0, 4, 9, 4), (0, 4, 9, 4), (1, 6, 5, 4)],
              q_all(3)))

TESTS.append(("det10_dst_eq_both", [5, 1],
              [(0, 4, 4, 4), (0, 4, 4, 4), (1, 6, 4, 4)],
              q_all(3)))

TESTS.append(("det11_src1_eq_src2", [4, 2],
              [(0, 3, 8, 8), (1, 5, 3, 3)],
              q_all(2)))

TESTS.append(("det12_src_ordering", [3, 6, 1],
              [(0, 1, 9, 9), (1, 2, 9, 9), (2, 3, 1, 2), (2, 4, 2, 1)],
              q_all(4)))

TESTS.append(("det13_reg0_ordinary", [2, 5, 3],
              [(0, 0, 0, 0), (1, 5, 0, 0), (2, 0, 5, 0), (0, 6, 0, 0)],
              q_all(4)))

TESTS.append(("det14_reg31_boundary", [2, 5, 3],
              [(0, 31, 31, 31), (1, 30, 31, 31), (2, 31, 30, 30), (0, 7, 31, 31)],
              q_all(4)))

TESTS.append(("det15_memory_like_no_dep", [1, 2, 5],
              [(2, 4, 2, 2), (2, 5, 2, 2), (2, 6, 2, 2), (1, 3, 4, 5)],
              q_all(4)))

TESTS.append(("det16_multiple_terminals", [2, 6, 3],
              [(0, 1, 9, 9), (1, 2, 1, 1), (2, 3, 1, 1), (0, 4, 1, 1)],
              q_all(4)))

TESTS.append(("det17_repeated_queries", [3, 5],
              [(0, 1, 9, 9), (1, 2, 1, 1), (0, 3, 2, 2), (1, 4, 3, 3)],
              ["p2", "p2", "p2", "d2", "d2", "p2", "d2", "p0", "p0", "d0", "d0"]))

TESTS.append(("det18_nonsequential_queries", [3, 5],
              [(0, 1, 9, 9), (1, 2, 1, 1), (0, 3, 2, 2), (1, 4, 3, 3)],
              ["p3", "p0", "d2", "p1", "d0", "p2", "d3", "d1"]))

TESTS.append(("det19_conceptual_8cycles", [1, 2, 5],
              [(2, 4, 2, 2), (0, 2, 2, 2), (2, 5, 2, 2), (1, 3, 4, 5)],
              q_all(4)))

TESTS.append(("det20_zero_latency", [0, 4, 0],
              [(0, 1, 9, 9), (1, 2, 1, 1), (2, 3, 2, 2), (1, 4, 3, 3), (0, 5, 4, 4)],
              q_all(5)))

# 32-line latency file; opcode 31 and opcode 0 used
_lat32 = [((k * 3 + 1) % 8) for k in range(32)]
_lat32[0] = 1
_lat32[31] = 9
TESTS.append(("det21_opcode31_boundary", _lat32,
              [(31, 1, 9, 9), (0, 2, 1, 1), (31, 31, 2, 2), (0, 0, 31, 31)],
              q_all(4)))

TESTS.append(("det22_invalid_index_query", [2, 3],
              [(0, 1, 9, 9), (1, 2, 1, 1), (0, 3, 2, 2)],
              ["p3", "d3", "p100", "d100", "p0", "d0", "p2", "d2"]))

TESTS.append(("det23_mixed_dag", [0, 1, 2, 4, 7],
              [(3, 1, 20, 21),   # 0: entry, lat4
               (4, 2, 22, 23),   # 1: entry, lat7
               (1, 3, 1, 2),     # 2: join of 0,1
               (0, 4, 1, 1),     # 3: zero-latency consumer of 0
               (2, 5, 3, 4),     # 4: join of 2,3
               (4, 1, 1, 5),     # 5: dst==src1 alias, reads 0 and 4
               (1, 6, 1, 1),     # 6: reads r1 -> latest writer is 5
               (3, 7, 2, 6),     # 7: join of 1,6
               (0, 8, 24, 24),   # 8: independent entry, lat0
               (2, 8, 8, 8),     # 9: dst==both alias on r8 -> dep 8
               (1, 9, 8, 7),     # 10: join of 9,7
               (4, 10, 9, 9)],   # 11: src1==src2 -> dep 10 twice
              q_all(12)))

TESTS.append(("det24_all_same_reg", [3, 1, 0, 6],
              [((i % 4), 5, 5, 5) for i in range(8)],
              q_all(8)))

TESTS.append(("det25_depth_ties", [3, 2, 6],
              [(0, 1, 20, 20),   # comp 3
               (1, 2, 21, 21),   # comp 2
               (1, 3, 1, 1),     # depth 3 comp 5
               (0, 4, 2, 2),     # depth 2 comp 5   (tie with 2)
               (2, 5, 3, 4),     # depth 5 comp 11
               (2, 6, 4, 3)],    # depth 5 comp 11  (terminal tie for progDepth)
              q_all(6)))

_n26 = 200000
TESTS.append(("det26_large_200k", [((k * 3 + 1) % 8) for k in range(32)],
              large_trace(_n26),
              [w for i in ([0] + list(range(19999, _n26, 20000)) + [_n26 - 1])
                 for w in ("p%d" % i, "d%d" % i)]))

TESTS.append(("det27_out_of_range_regs", [2, 5],
              [(0, 0, 9, 9),        # 0: writes r0
               (1, 32, 0, 0),       # 1: dst 32 -> write ignored (reads r0: dep 0)
               (0, 3, 0, 0),        # 2: r0 producer must still be inst 0
               (0, 29, 9, 9),       # 3: writes r29
               (1, -3, 29, 29),     # 4: dst -3 -> write ignored
               (0, 7, 29, 29),      # 5: r29 producer must still be inst 3
               (1, 1, 9, 9),        # 6: writes r1
               (0, 8, 33, 33),      # 7: src 33 -> Entry (a mask bug would hit r1)
               (0, 10, -1, -1)],    # 8: src -1 (=UINT_MAX) -> Entry
              q_all(9)))

TESTS.append(("det28_no_queries", [4, 1],
              [(0, 1, 9, 9), (1, 2, 1, 1)],
              []))

TESTS.append(("det29_dense_latest_wins", [1, 2, 3, 0],
              [((i * 3) % 4, 3 if i % 2 == 0 else (4 + i % 3), 3, (4 + (i + 1) % 3))
               for i in range(20)],
              q_all(20)))

TESTS.append(("det30_all_zero_latency", [0],
              [(0, 1, 1, 1), (0, 2, 1, 1), (0, 3, 2, 2)],
              q_all(3)))


def emit(name, lat, trace, queries):
    d = os.path.join(OUT, name)
    os.makedirs(d, exist_ok=True)
    lat_text = "".join("%d\n" % v for v in lat)
    trc_text = "".join("%d %d %d %d\n" % t for t in trace)
    with open(os.path.join(d, "lat.dat"), "w", newline="\n") as f:
        f.write(lat_text)
    with open(os.path.join(d, "trace.in"), "w", newline="\n") as f:
        f.write(trc_text)
    with open(os.path.join(d, "cmd.txt"), "w", newline="\n") as f:
        f.write(" ".join(queries) + "\n")
    # expected output: parse the files exactly like the driver would
    latencies = oracle.parse_latency_file(lat_text)
    parsed = oracle.parse_trace_file(trc_text)
    assert len(parsed) == len(trace)
    exp = oracle.expected_cli_output("lat.dat", "trace.in", len(lat), parsed,
                                     latencies, queries)
    with open(os.path.join(d, "expected.out"), "w", newline="\n") as f:
        f.write(exp)


def main():
    names = set()
    for name, lat, trace, queries in TESTS:
        assert name not in names, name
        names.add(name)
        assert 1 <= len(lat) <= 32
        emit(name, lat, trace, queries)
    print("materialized %d deterministic tests under %s" % (len(TESTS), OUT))


if __name__ == "__main__":
    main()
