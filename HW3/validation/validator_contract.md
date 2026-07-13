# HW3 Validator Contract — behavioral specification (implementation-free)

This is the frozen behavioral contract for black-box validation of the
046267 HW3 data-dependency analyzer. It contains public behavior only —
no implementation strategy, no data-structure or algorithm advice.

## 1. Public API (from `dflow_calc.h` — a public file the validator MAY read)

- `MAX_OPS` = 32 (dflow_calc.h:15).
- `ProgCtx` = `void *`; `PROG_CTX_NULL` = `NULL` (dflow_calc.h:19-20).
- `InstInfo` fields in order (dflow_calc.h:24-29):
  `unsigned int opcode; int dstIdx; unsigned int src1Idx; unsigned int src2Idx;`
- `ProgCtx analyzeProg(const unsigned int opsLatency[], const InstInfo progTrace[], unsigned int numOfInsts);`
  Returns queryable context or `PROG_CTX_NULL` on failure. Input arrays are
  `const` and must not be modified by the analyzer.
- `void freeProgCtx(ProgCtx ctx);` frees all context resources.
- `int getInstDepth(ProgCtx ctx, unsigned int theInst);`
  `>=0` = dependency depth in cycles; `<0` = invalid instruction index.
  Instructions depending only on Entry return 0.
- `int getInstDeps(ProgCtx ctx, unsigned int theInst, int *src1DepInst, int *src2DepInst);`
  Writes producer trace-indices through the pointers (`-1` = Entry).
  Returns exactly `0` on success, `<0` on error (e.g., invalid index).
- `int getProgDepth(ProgCtx ctx);` longest Entry→Exit path in cycles.

## 2. Semantics (official)

- Only true register RAW dependencies. No WAR/WAW, no memory-induced
  dependencies, no structural hazards, no opcode-specific semantics.
- ≤32 architectural registers, indices 0..31. Register 0 is ordinary and
  writable; every write to any register replaces its content.
- Trace record order: `opcode dst src1 src2`; commit order; indices zero-based.
- Direct dependency of a source operand of instruction i = the most recent
  earlier instruction whose destination equals that source register, else
  Entry (`-1`). Sources are resolved independently of each other and before
  instruction i's own destination write takes effect (an instruction never
  depends on itself, even when dst == src1 and/or dst == src2).
- Latency of opcode k = `opsLatency[k]`.
- depth(i) = latency-weighted longest path from Entry to the START of i
  (i's own latency excluded). Equivalently:
  completion(p) = depth(p) + latency(p); depth(i) = max over i's producers of
  completion(producer), with 0 for Entry-only.
- Program depth = longest Entry→Exit path = max over all instructions of
  completion(i) for a nonempty trace. Path weight is the latency sum, not the
  hop count (a longer-in-instructions path may be shorter in cycles).
- Official conceptual example: LOAD R4←[R2]; ADDI R2←R2+64; LOAD R5←[R2];
  MUL R3←R4,R5 with latencies ADDI=1, MUL=2, LOAD=5 → program depth 8
  (second LOAD depends on ADDI via R2; MUL depends on both LOADs; the two
  LOADs have no memory dependency between them).

## 3. Driver / CLI contract (from `dflow_main.c` — a public official file the validator MAY read)

- Executable: `dflow_calc`. Invocation:
  `dflow_calc <opsLatencyFile> <traceFile> [query ...]`
- argc < 3 → usage text printed exactly as coded in dflow_main.c:119-123, exit 1.
- Latency file: one decimal per line; line n = opcode n; ≤ MAX_OPS lines.
- Trace file: 4 whitespace-separated decimals per line (`op dst src1 src2`);
  empty and `#`-prefixed lines skipped; max line length 80 chars.
- Driver exits with an error before calling `analyzeProg` when the trace
  contains 0 instructions — the empty trace is unreachable via the CLI.
- Output lines (exact printf formats):
  - always: `getProgDepth()==%d\n`
  - `p<N>`: `getDepDepth(%u)==%d\n` on success, else `Error %d for getDepDepth(%u)\n`
  - `d<N>`: `getInstDeps(%u)=={%d,%d}\n` on success, else `Error %d for getInstDeps(%u)\n`
  - preceded by the two "Reading ..." progress lines coded in dflow_main.c:140-151.

## 4. Official fixtures

Located in `examples/` (authoritative, MUST NOT be modified):

- `opcode1.dat` — 6 opcode latencies.
- `example1.in` + `opcode1-example1.out`, args: `p0 p3 p5 p7 p9 d3 d9`.
- `example2.in` + `opcode1-example2.out`, args: `p0 p10 p14 d4 d14`.
- Line 1 of each `.out` is a `#` comment recording the command line; program
  stdout must match the remaining lines exactly. Official files use LF; on
  this Windows host the CRT emits CRLF, so `\r\n`→`\n` normalization (and
  nothing more) is permitted and must be documented.

Community fixtures (NON-authoritative, provenance: course community test
zip) are staged under `validation/fixtures/` (`tests/`, `N&R_FINAL_TESTS/`,
`N&R_INCLUDE_SEGEL/` — inputs, expected outputs, run scripts). They may be
used as secondary differential cross-checks only; on any disagreement, the
validator's own specification-derived oracle and the official `examples/`
take precedence, and the discrepancy must be reported, not silently adopted.

## 5. Agreed defensive behavior (NOT officially pinned — test as stated)

| Case | Contracted behavior |
|---|---|
| Invalid instruction index (>= numOfInsts) | getInstDepth → -1; getInstDeps → -1, out-pointers unmodified |
| numOfInsts == 0 | analyzeProg returns a valid non-NULL ctx; getProgDepth → 0; any instruction query fails with -1 |
| ctx == NULL | getInstDepth/getInstDeps/getProgDepth → -1; freeProgCtx(NULL) is a no-op |
| NULL out-pointer(s) in getInstDeps | return -1, nothing written |
| Zero latency opcode | legal, contributes 0 cycles |
| dst register outside 0..31 | that write is ignored (no producer recorded) |
| src register outside 0..31 | treated as Entry (-1) |
| Same register as both sources | both report the same latest producer |
| Repeated queries / non-sequential queries / multiple live contexts | all supported; results independent of query order and of other contexts |
| Analyzer stdout/stderr | the analyzer itself prints nothing |
| Integer overflow of accumulated depth | out of contract — do not test |

## 6. Environment facts for the validator

- No `make`, no `gcc`/`g++`, no WSL, no Valgrind on this host.
- C toolchain: `python -m ziglang cc` (Clang-compatible driver; supports
  `-std=c99 -Wall -O2`, `-fsanitize=...` subject to Windows target support).
- Python 3.11.9 available for oracle/generators.
- The official build equivalence used for the product under test:
  compile `dflow_calc.c` and `dflow_main.c` with `-std=c99 -Wall -O2`,
  link into `dflow_calc(.exe)`.
- A validator API harness may include `dflow_calc.h` and link against the
  compiled implementation object `dflow_calc.o` without reading any
  implementation source.
