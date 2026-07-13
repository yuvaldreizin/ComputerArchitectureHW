#!/usr/bin/env python3
"""Stress-trace generator (fully deterministic, formula-based, no RNG).

Traces are materialized lazily at run time by the frozen runner; this file
plus oracle.py fully determine inputs and expected outputs.

Stress cases:
  chain_150k        150,000 instructions forming one dependent chain
                    (inst i reads the register written by inst i-1).
  wide_200k         200,000 mostly-independent instructions: a 32-wide first
                    layer, then a flat bulk that only reads the stable first
                    layer and dumps results into r0 (huge number of
                    terminals, depth ~2 layers).
  repwrite_200k     200,000 instructions with very frequent repeated writes
                    to one hot register + periodic readers (latest-wins under
                    pressure).
  forkjoin_120k     120,000 instructions in 31-fork + 1-join blocks (deep
                    layered DAG, ~3750 layers).
  timing pair       chain-shaped traces at 25,000 and 100,000 insts used only
                    for the linear-scaling sanity check (WARN, non-gating).
"""

LAT32 = [((k * 5 + 2) % 11) for k in range(32)]  # fixed 32-line latency file
for _k in (0, 7):
    LAT32[_k] = 0  # ensure some zero-latency opcodes exist


def chain(n):
    t = []
    for i in range(n):
        src = i % 32
        dst = (i + 1) % 32
        op = i % 32
        t.append((op, dst, src, src))
    return t


def wide(n):
    t = []
    for k in range(32):
        t.append((k, k, k, k))  # first layer: reads own (unwritten) reg -> Entry
    for i in range(32, n):
        s1 = 1 + (i % 31)
        s2 = 1 + ((i * 7) % 31)
        t.append((i % 32, 0, s1, s2))  # bulk: read stable layer, dump to r0
    return t


def repwrite(n):
    t = [(1, 6, 6, 6), (2, 7, 7, 7)]  # two stable feeders (Entry)
    for i in range(2, n):
        if i % 100 == 0:
            t.append((i % 32, 8, 5, 6))   # periodic reader of hot r5
        else:
            t.append((i % 32, 5, 6, 7))   # repeated writes to hot r5
    return t


def forkjoin(n):
    t = []
    i = 0
    while i < n:
        blk = i // 32
        for f in range(1, 32):
            if i >= n:
                break
            t.append(((blk + f) % 32, f, 0, 0))  # forks read r0
            i += 1
        if i < n:
            j1 = 1 + (blk % 31)
            j2 = 1 + ((blk * 3) % 31)
            t.append((blk % 32, 0, j1, j2))      # join writes r0
            i += 1
    return t


STRESS = [
    ("stress_chain_150k", chain, 150000),
    ("stress_wide_200k", wide, 200000),
    ("stress_repwrite_200k", repwrite, 200000),
    ("stress_forkjoin_120k", forkjoin, 120000),
]

TIMING = [
    ("timing_chain_25k", chain, 25000),
    ("timing_chain_100k", chain, 100000),
]


def queries_for(trace):
    n = len(trace)
    idxs = sorted(set([0, n - 1] + list(range(0, n, max(1, n // 32)))))
    out = []
    for i in idxs:
        out.append("p%d" % i)
        out.append("d%d" % i)
    return out
