# HW3 Assignment Contract — 046267 Computer Architecture, Data Dependency Analysis

Normalized, source-referenced contract. Every clause cites the authoritative file
and line number. Authority order: `dflow_calc.h` > (`dflow_main.c`, `makefile`,
`examples/*`) > assignment PDF (`.claude-work/official/CompArch-hw3.pdf`) >
standard RAW semantics (only where all official sources are silent).

Date compiled: 2026-07-13.

## 0. Supplied files and provenance

| File | Role |
|---|---|
| `dflow_calc.h` | Public API (authoritative for types/constants/returns) |
| `dflow_main.c` | Official driver (authoritative for CLI/output format) |
| `makefile` | Official build (authoritative for compiler/flags/target) |
| `dflow_calc-skeleton.c` | Skeleton for the single submission file |
| `examples/opcode1.dat` | Official latency fixture |
| `examples/example1.in`, `examples/example2.in` | Official trace fixtures |
| `examples/opcode1-example1.out`, `examples/opcode1-example2.out` | Official expected outputs |
| `__MACOSX/*` | macOS zip resource-fork junk; no semantic content |

The Hebrew assignment PDF was **not** supplied inside `HW3/`; the official PDF
`CompArch-hw3.pdf` was recovered from `../CompArchTests.zip` (entry
`HW3/CompArch-hw3.pdf`) and stored at `.claude-work/official/CompArch-hw3.pdf`.
The same zip contains the original assignment bundle `CompArch-hw3.zip`; its
files match the locally supplied ones **exactly** after CRLF normalization,
except the line-1 banner comment (`Winter 20/21` vs. no semester tag).
The referenced `CompArch_HW3_AI_Agent_Specification.md` does not exist anywhere
in the repository; the task prompt's section 3 restatement was used in its
place and verified against the PDF — no conflicts found.

## 1. Public types and constants (`dflow_calc.h`)

- `MAX_OPS` = 32 — max number of opcodes (dflow_calc.h:15).
- `ProgCtx` = `void *` (dflow_calc.h:19); `PROG_CTX_NULL` = `NULL` (dflow_calc.h:20).
- `InstInfo` fields, exactly this order (dflow_calc.h:24-29):
  1. `unsigned int opcode;`
  2. `int dstIdx;` (signed — note the asymmetry with the sources)
  3. `unsigned int src1Idx;`
  4. `unsigned int src2Idx;`

## 2. Function contracts (`dflow_calc.h`)

### `ProgCtx analyzeProg(const unsigned int opsLatency[], const InstInfo progTrace[], unsigned int numOfInsts)` (dflow_calc.h:37)
- `opsLatency` has `MAX_OPS` entries; unused entries are 0 (dflow_calc.h:32-33).
- `progTrace` is the commit-order trace; `numOfInsts` its length (dflow_calc.h:34-35).
- Returns a queryable context, or `PROG_CTX_NULL` on failure (dflow_calc.h:36).
- Both input arrays are `const` and must not be modified.
- The driver keeps `theProg` alive until after `freeProgCtx` (dflow_main.c:190-191),
  so retaining pointers into it is permitted; not relied upon here.

### `void freeProgCtx(ProgCtx ctx)` (dflow_calc.h:42)
- Frees all resources of the context. Driver calls it exactly once, with a
  non-NULL ctx (dflow_main.c:190).

### `int getInstDepth(ProgCtx ctx, unsigned int theInst)` (dflow_calc.h:50)
- Returns the dataflow dependency depth in clock cycles (dflow_calc.h:44).
- Instructions depending only on Entry return 0 (dflow_calc.h:45).
- Returns `>= 0` = depth; `< 0` = invalid instruction index for this context
  (dflow_calc.h:48). The exact negative value is not pinned by the header;
  the driver prints whatever negative value is returned
  (`"Error %d for getDepDepth(%u)\n"`, dflow_main.c:172).

### `int getInstDeps(ProgCtx ctx, unsigned int theInst, int *src1DepInst, int *src2DepInst)` (dflow_calc.h:59)
- Writes the trace index of the producer of src1/src2 through the out-pointers;
  `-1` when the source depends on "entry" (dflow_calc.h:55-56).
- Returns `0` for success, `< 0` for error (e.g., invalid instruction index)
  (dflow_calc.h:57). Return value is a status code only (PDF p.2, item 4).
- Driver prints `"getInstDeps(%u)=={%d,%d}\n"` on rc==0, else
  `"Error %d for getInstDeps(%u)\n"` (dflow_main.c:178-183). Note the driver
  treats **any** rc != 0 as error, so success must be exactly 0.

### `int getProgDepth(ProgCtx ctx)` (dflow_calc.h:65)
- Longest execution path Entry→Exit in clock cycles (dflow_calc.h:61-63).
- No error return is defined; driver always prints
  `"getProgDepth()==%d\n"` (dflow_main.c:159).

## 3. Semantics (PDF pages 1-3, verified against examples)

- Model **RAW register dependencies only** (PDF p.1 "תלויות האמיתיות (RAW) בלבד").
  No WAR/WAW/false deps, no memory-based deps ("אנו מתעלמים מתלויות מידע
  שנובעות מכתיבות/קריאות לזיכרון הראשי", PDF p.3), no structural hazards
  (PDF p.1).
- At most 32 architectural registers, indices 0..31; register 0 (and every
  register) is ordinary — every assignment changes its content (PDF p.3
  "הנחות נוספות").
- Trace line/record order: `opcode dst src1 src2` (PDF p.3; dflow_main.c:74-77).
- Trace is in architectural commit order; instruction indices are zero-based
  (PDF p.2 item 4, "החל מאפס").
- Direct dependency of a source operand of instruction i = the most recent
  earlier instruction whose `dstIdx` equals that source register; if none,
  the source depends on Entry (`-1`). Both sources resolved independently,
  and **before** instruction i's own destination write takes effect
  (an instruction cannot depend on itself; commit order).
- depth(i) = latency-weighted longest path from Entry to the **start** of i,
  excluding i's own latency (PDF p.2 item 3: "עד לתחילת הפקודה (כלומר, לא
  כולל משך ביצוע הפקודה עצמה)"). Equivalent recurrence:
  - completion(p) = depth(p) + opsLatency[opcode(p)]
  - depth(i) = max over its (up to two) producers of completion(producer),
    0 for Entry.
- Path weight = sum of instruction latencies, not node count (PDF p.2).
- Program depth = longest path Entry→Exit = max over all i of completion(i)
  for a nonempty trace (PDF p.1-2; Exit depends on all instructions no other
  instruction depends on — max over terminals equals max over all).
- Worked conceptual example (PDF p.1-2): LOAD R4,8[R2]; ADDI R2,R2,64;
  LOAD R5,8[R2]; MUL R3,R4,R5 with ADDI=1, MUL=2, LOAD=5 → program depth 8.
- Verified against official example1 (hand computation reproduces every value
  in `opcode1-example1.out`): depths {i0..i9} = 0,0,1,1,1,8,8,8,9,13,
  progDepth 14, deps(3)={0,-1}, deps(9)={8,7}.

## 4. Driver / CLI contract (`dflow_main.c`)

- Usage (argc < 3): prints exactly (dflow_main.c:119-123, called at 136-138):
  ```
  Usage: dflow_calc <opcodes info. filename> <program filename> [<Query> <Query>...]
  \tQuery: [p|d]<program line#> - Report [dependency depth| dependencies of this inst.]
  Example: dflow_calc opcode.dat example1.in d4 d7 p12
  ```
  then `exit(1)`.
- Arg1 = opcode-latency file: one decimal per line, line n = opcode n, at most
  `MAX_OPS` lines (dflow_main.c:90-117); unread entries stay 0.
- Arg2 = trace file: lines of 4 decimals `op dst src1 src2`; empty lines and
  `#`-prefixed lines are skipped (dflow_main.c:57-59); a line buffer of 81
  chars caps line length at 80 (dflow_main.c:34).
- The driver exits before calling `analyzeProg` if the trace has 0
  instructions (dflow_main.c:147-150) → the empty trace is **never exercised
  through the official CLI**.
- On `analyzeProg` == NULL: `"Error on invocation to analyzeCtx()\n"`, exit(2)
  (dflow_main.c:154-157).
- Program depth always printed: `"getProgDepth()==%d\n"` (dflow_main.c:159).
- Queries argv[3..]: `p<N>` → getInstDepth; `d<N>` → getInstDeps; formats as
  quoted in §2 (dflow_main.c:161-188). N parsed with strtol base 10.

## 5. Build contract (`makefile`)

- Language auto-detected from which implementation file exists; must have
  **exactly one** of `dflow_calc.c` / `dflow_calc.cpp` (makefile:21-23).
- The supplied skeleton is C (`dflow_calc-skeleton.c`) and the PDF names
  `dflow_calc.c` as the skeleton (PDF p.4 item 2) → **selected file:
  `dflow_calc.c`**.
- C path: `gcc -c -std=c99 -Wall -O2 -o dflow_calc.o dflow_calc.c`;
  `gcc -c -std=c99 -Wall -O2 -o dflow_main.o dflow_main.c`;
  link `gcc -o dflow_calc dflow_main.o dflow_calc.o`
  (makefile:7-8, 17, 34-39, 49-50). DEBUG=1 swaps -O2 for `-g -O0`.
- Executable name: `dflow_calc` (makefile:4,35).
- `make clean`: `rm -f dflow_calc dflow_main.o dflow_calc.o` (makefile:53-55).

## 6. Official examples mapping (`examples/`)

`opcode1.dat` latencies: opcode0=1, opcode1=1, opcode2=1, opcode3=4,
opcode4=2, opcode5=7 (6 opcodes).

| Trace | Args (from line 1 of the .out) | Expected output |
|---|---|---|
| example1.in (10 insts) | `opcode1.dat example1.in p0 p3 p5 p7 p9 d3 d9` | opcode1-example1.out |
| example2.in (15 insts) | `opcode1.dat example2.in p0 p10 p14 d4 d14` | opcode1-example2.out |

The first line of each `.out` is a `#` comment recording the command; the
program's stdout is expected to match the remaining lines byte-for-byte
(LF endings in the official files; on Windows the MinGW/zig CRT emits CRLF,
so comparison normalizes `\r\n` → `\n` — documented deviation, Windows-only).

## 7. Resolved ambiguities (decision + basis)

| # | Question | Decision | Basis |
|---|---|---|---|
| A1 | Exact negative value for invalid index | `-1` | Header only requires `<0` (dflow_calc.h:48,57); `-1` chosen; driver prints the value, never compares it to a constant. |
| A2 | Empty trace (`numOfInsts==0`) | Return a valid ctx; `getProgDepth`→0; every instruction query fails (index invalid) | Unreachable via official driver (dflow_main.c:147-150); header does not declare it a failure; benign defensive choice. NOT officially pinned. |
| A3 | `ctx == NULL` in queries | `getInstDepth`/`getInstDeps` → -1; `getProgDepth` → -1; `freeProgCtx(NULL)` no-op | No official definition (driver never passes NULL, dflow_main.c:154-157,190); defensive. NOT officially pinned. |
| A4 | NULL out-pointers in `getInstDeps` | return -1, write nothing | No official definition; defensive. NOT officially pinned. |
| A5 | Out-pointers on failure | left unmodified | No official definition; defensive choice, stated so tests may rely on it. |
| A6 | Register index out of 0..31 in a trace | dst outside 0..31: write ignored; src outside 0..31: treated as Entry | PDF guarantees ≤32 regs; guard exists only to avoid memory corruption on non-conforming input. NOT officially pinned. |
| A7 | Zero latency | Legal; contributes 0 cycles | Header: unused entries "would be 0" (dflow_calc.h:33); arithmetic handles 0 naturally. |
| A8 | `dstIdx` signed vs `srcIdx` unsigned | Match header exactly; compare via int | dflow_calc.h:26-28. |
| A9 | Same register both sources | Both report the same latest producer | §3 rule applied per-source; no official exception exists. |
| A10 | Filename/executable discrepancies | None found | PDF, makefile, driver usage, and .out headers all agree on `dflow_calc`. |
| A11 | Integer overflow of depths | Not modeled, not tested | No official contract; inputs stay in int range. |

## 8. Submission contract (PDF p.4)

- Archive `hw3_ID1_ID2.tar.gz` containing **exactly one** file:
  `dflow_calc.c` (no directories, no extra files).
- Source must contain reasonable internal documentation.
- Must build and run on the official course VM with the original makefile and
  unmodified helper files ("קוד שלא יתקמפל יגרור ציון 0").
- Deadline per current course run: 18 July 2026, 23:55 (the PDF's printed
  date belongs to a previous semester).
