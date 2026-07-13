#!/usr/bin/env python3
"""Independent reference oracle for 046267 HW3 data-dependency analyzer.

Implemented ONLY from validation/validator_contract.md (SHA-256
883704947bba58bb230afd867be9a656b68d979e1bd8faf8e38bc596027041b6),
the official fixtures in examples/, and the public files dflow_calc.h /
dflow_main.c. No implementation source was consulted (none exists yet).

Semantics (contract section 2 and 5):
  * RAW-only register dependencies. The producer of a source operand of
    instruction i is the most recent EARLIER instruction whose destination
    register equals that source register, else Entry (-1). Sources are
    resolved before i's own destination write takes effect (no
    self-dependence even when dst == src1/src2).
  * latency(op) = opsLatency[op] (opcodes without a latency-file line -> 0).
  * depth(i)   = max over producers p of (depth(p) + latency(p)); 0 if all
                 producers are Entry.
  * completion(i) = depth(i) + latency(i).
  * program depth = max over all i of completion(i); 0 for an empty trace.
  * dst outside 0..31: the write is ignored (no producer recorded).
  * src outside 0..31: treated as Entry (-1).
  * Register 0 is ordinary.
"""

MAX_OPS = 32
NUM_REGS = 32


def analyze(latencies, trace):
    """Analyze a trace.

    latencies: sequence of ints; index = opcode. Missing entries (opcode >=
               len(latencies)) have latency 0, mirroring the driver's
               zero-initialised opsLatency[MAX_OPS] array.
    trace:     sequence of (opcode, dst, src1, src2) int tuples. dst may be
               any int (out of 0..31 -> write ignored); src may be any int
               (out of 0..31 -> Entry).

    Returns dict with:
      deps        list of (src1DepInst, src2DepInst) per instruction (-1 = Entry)
      depths      list of depth(i) per instruction
      completions list of depth(i)+latency(i)
      prog_depth  int
    """

    def lat(op):
        if 0 <= op < len(latencies):
            return latencies[op]
        return 0

    last_writer = [-1] * NUM_REGS
    deps = []
    depths = []
    completions = []
    prog_depth = 0

    for i, (op, dst, s1, s2) in enumerate(trace):
        p1 = last_writer[s1] if 0 <= s1 < NUM_REGS else -1
        p2 = last_writer[s2] if 0 <= s2 < NUM_REGS else -1
        d = 0
        for p in (p1, p2):
            if p >= 0:
                c = completions[p]
                if c > d:
                    d = c
        deps.append((p1, p2))
        depths.append(d)
        comp = d + lat(op)
        completions.append(comp)
        if comp > prog_depth:
            prog_depth = comp
        if 0 <= dst < NUM_REGS:
            last_writer[dst] = i

    return {
        "deps": deps,
        "depths": depths,
        "completions": completions,
        "prog_depth": prog_depth,
    }


# ---------------------------------------------------------------------------
# CLI-level helpers: parse the driver's file formats and reproduce the
# driver's exact stdout (dflow_main.c printf formats).
# ---------------------------------------------------------------------------

def parse_latency_file(text):
    """Parse a latency file exactly like readOpsLatency: one decimal per
    line, every line counts (<= MAX_OPS lines). Returns list of ints."""
    vals = []
    for line in text.splitlines():
        vals.append(int(line.strip() or "0", 10))
    return vals


def parse_trace_file(text):
    """Parse a trace file like readProgram: skip empty lines and lines whose
    first non-space char is '#'; otherwise 4 whitespace-separated decimals
    (op dst src1 src2). Values wrap like C: dst -> int32, src -> uint32."""
    trace = []
    for line in text.splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        f = s.split()
        op = int(f[0], 10) & 0xFFFFFFFF          # unsigned int opcode
        dst = int(f[1], 10)                       # int dstIdx
        # emulate int32 wraparound for dst
        dst = (dst + 2**31) % 2**32 - 2**31
        s1 = int(f[2], 10) & 0xFFFFFFFF           # unsigned int src1Idx
        s2 = int(f[3], 10) & 0xFFFFFFFF           # unsigned int src2Idx
        trace.append((op, dst, s1, s2))
    return trace


def expected_cli_output(lat_fname_arg, trace_fname_arg, num_ops, trace, latencies, queries):
    """Build the driver's exact expected stdout (LF endings).

    lat_fname_arg / trace_fname_arg: the strings passed on the command line
    (they appear verbatim in the 'Reading ...' progress lines).
    num_ops: number of lines in the latency file.
    queries: list of strings like 'p3' / 'd9' (as passed in argv).
    """
    r = analyze(latencies, trace)
    out = []
    out.append("Reading the opcodes latency info from %s ... Got latency for %d opcodes"
               % (lat_fname_arg, num_ops))
    out.append("Reading the program file %s ... Found %d instructions"
               % (trace_fname_arg, len(trace)))
    out.append("getProgDepth()==%d" % r["prog_depth"])
    n = len(trace)
    for q in queries:
        kind, idx = q[0], int(q[1:], 10)
        if kind == "p":
            if 0 <= idx < n:
                out.append("getDepDepth(%u)==%d" % (idx, r["depths"][idx]))
            else:
                # contract section 5: invalid index -> -1
                out.append("Error -1 for getDepDepth(%u)" % idx)
        elif kind == "d":
            if 0 <= idx < n:
                out.append("getInstDeps(%u)=={%d,%d}" % (idx, r["deps"][idx][0], r["deps"][idx][1]))
            else:
                out.append("Error -1 for getInstDeps(%u)" % idx)
        else:
            raise ValueError("bad query " + q)
    return "\n".join(out) + "\n"
