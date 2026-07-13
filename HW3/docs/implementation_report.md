# HW3 Implementation Report — dflow_calc.c

## 1. Requirements summary

Implement the five-function analyzer API of `dflow_calc.h` for a dynamic
commit-order instruction trace: per-source direct RAW producers, per-
instruction latency-weighted dependency depth (excluding own latency), and
total Entry→Exit program depth. Register dependencies only (no WAR/WAW/
memory/structural effects), ≤32 ordinary registers (0..31, register 0 not
special). Exactly one submission file (`dflow_calc.c`), building with the
untouched official makefile, no output from the analyzer, no reliance on
modified helper files. Full normalized contract with file:line citations:
[assignment_contract.md](assignment_contract.md).

## 2. Authoritative files inspected

`dflow_calc.h` (API/types/status semantics), `dflow_main.c` (CLI/format),
`makefile` (build), `dflow_calc-skeleton.c` (baseline), `examples/*`
(fixtures + expected outputs), official Hebrew PDF `CompArch-hw3.pdf`
(recovered from `../CompArchTests.zip` → `.claude-work/official/`; the
locally supplied files match the official bundle exactly after CRLF
normalization, apart from the semester banner comment on line 1).
`CompArch_HW3_AI_Agent_Specification.md` does not exist in the repository;
the task prompt's semantic restatement was used and verified against the
PDF with no conflicts.

## 3. Design

### Data structures
One heap-allocated `ProgAnalysis` per context (the opaque `ProgCtx`):
`numOfInsts`, three `int` arrays of length `numOfInsts` (`src1Dep`,
`src2Dep`, `depth`), and scalar `progDepth`. A stack-local
`latestWriter[32]` table exists only during analysis. No global state →
arbitrarily many independent live contexts.

### Invariants
- Before processing instruction i, `latestWriter[r]` = index of the latest
  instruction j < i with `dstIdx == r`, or −1 (Entry value only).
- After processing i, `src1Dep[i]`/`src2Dep[i]`/`depth[i]` are final (the
  trace is in commit order, producers always precede consumers, so dynamic
  programming over the trace order is valid — no recursion, no traversal).

### Depth recurrence
`completion(p) = depth(p) + opsLatency[opcode(p)]`;
`depth(i) = max(ready(src1), ready(src2))` with `ready = 0` for Entry, else
`completion(producer)`; `progDepth = max_i completion(i)` — Exit depends on
every otherwise-unconsumed instruction with zero own weight, so the max over
terminals equals the max over all instructions.

### Why sources are resolved before the destination update
An instruction reads its operands, then writes its result. Recording
`latestWriter[dstIdx] = i` only after resolving both sources makes
`dst==src1`, `dst==src2`, and `dst==both` fall out correctly (dependency on
the *previous* writer, never on itself). This matches commit-order RAW
semantics; hand-verified against official example1 (e.g. inst 7 `0 17 17 2`
depends on inst 3, not itself; expected depth 8 reproduced).

### Correctness argument
Direct producers: by the loop invariant, the captured `latestWriter` values
are exactly "most recent earlier writer of that register", the contract's
definition. Depths: induction over commit order — assuming `depth[j]` is the
longest weighted Entry→start(j) path for all j < i, every Entry→start(i)
path ends with an edge from one of i's (≤2) producers or comes straight from
Entry, so the max of producer completions is the longest path to start(i).
Program depth: max completion over all instructions (see above).

### Error/edge behavior (contract table: assignment_contract.md §7)
NULL input arrays with nonzero count → `PROG_CTX_NULL`; empty trace → valid
context, `progDepth` 0, every index invalid; NULL ctx → −1 from all three
queries, `freeProgCtx(NULL)` no-op; invalid index or NULL out-pointer →
−1 with out-pointers untouched; success returns exactly 0 from
`getInstDeps`. Defensive-only guards for non-conforming input (opcode ≥ 32
→ latency 0, src ≥ 32 → Entry, dst outside 0..31 → ignored write) affect no
contract-conforming input.

### Complexity
- Analysis: O(numOfInsts) time (single pass, O(1) per instruction),
  O(numOfInsts + 32) memory.
- Queries: O(1) each, precomputed; no recursion anywhere.

### Memory ownership / cleanup
The context owns its four allocations; `freeProgCtx` releases all of them
and tolerates NULL members, which also handles partial-allocation failure in
`analyzeProg` (members are NULL-initialized before the array allocations).
Caller arrays are `const` and never written.

## 4. Build evidence

Original makefile targets could not be executed on this host (**no `make`,
no `gcc`** — Windows machine without native toolchain). The makefile's exact
C-path commands (makefile:34-39,49-50) were replicated with the
Clang-compatible `zig cc` driver:

```
python -m ziglang cc -c -std=c99 -Wall -O2 -o dflow_calc.o dflow_calc.c    # 0 warnings
python -m ziglang cc -c -std=c99 -Wall -O2 -o dflow_main.o dflow_main.c   # 0 warnings
python -m ziglang cc -o dflow_calc.exe dflow_main.o dflow_calc.o           # links clean
```

Result: `dflow_calc.exe` produced; `-Wall` clean on both translation units.
The source is strict portable C99 (stdlib only: `malloc`/`free` via
`stdlib.h` already included by the header), so the official
`gcc -std=c99 -Wall` build has no additional surface — but a genuine
`make`/gcc run was **not** performed locally (see §8).

## 5. Official example results (lead agent's run; validator re-ran independently)

Run from `examples/` so echoed argv matches the `.out` files; comparison =
byte-exact after stripping the leading `#` command comment and normalizing
CRLF→LF (Windows CRT emits CRLF; documented deviation, Windows-only):

- `dflow_calc opcode1.dat example1.in p0 p3 p5 p7 p9 d3 d9` → **EXACT MATCH**
- `dflow_calc opcode1.dat example2.in p0 p10 p14 d4 d14` → **EXACT MATCH**
- No-argument run prints the exact usage text, exit code 1.
- Zero-query run prints the two progress lines + `getProgDepth()==14`, exit 0.

## 6. Validation summary

Independent source-blind validation: see
[validation_report.md](validation_report.md) (validator-authored).
**Final verdict: PASS.** Hidden suite (129 files) was generated and frozen
**before** implementation began — contract hash
`883704947bba58bb230afd867be9a656b68d979e1bd8faf8e38bc596027041b6`, test
manifest hash
`6d4c87c166bd6670fe8d8021c03815b80341ebb18bdefb6aff96a533af94c25a`
(re-verified intact before and after every run), seeds
`SEED_SMALL=20260713`, `SEED_LARGE=987654321`. The lead agent never
inspected `validation/private/**`.

Final counts: official 2/2; deterministic 30/30; API harness 37/37;
random small 2200/2200; random large 104/104; stress 6/6 (timing ratio 1.0);
community secondary (non-gating) 256/256; UBSan sweep (officials +
30 deterministic + 200 small + 15 large + harness) zero diagnostics.
The first full-suite run recorded 6/104 large-test failures; adjudication
(90/90 clean re-runs across three configurations, including the exact
first-run conditions) classified them as environmental interference
(OneDrive-synced shared temp files rewritten ~2300 times), root-cause
evidence and preserved first-run results in the validation report. The
implementation was **not** modified in response (hash unchanged); no test
was weakened or removed.

## 7. Sanitizer / dynamic-analysis status

- **UBSan**: available (`zig cc -fsanitize=undefined -g -O0`); full UBSan CLI
  build and UBSan implementation object staged for the validator; lead's
  example1 UBSan run trapped nothing.
- **ASan**: **SKIPPED** — zig's AddressSanitizer runtime does not link on
  this Windows target (`lld-link: undefined symbol: __asan_handle_no_return`).
- **Valgrind**: **SKIPPED** — no Linux environment (no WSL) on this host.

## 8. Integrity evidence

- `sha256sum -c .claude-work/manifests/supplied_files.sha256` after all work:
  **all 13 supplied files OK** (header, driver, makefile, skeleton, 5 example
  files, 4 `__MACOSX` entries) — no supplied file changed.
- Implementation hash as validated:
  `eb67999a73a61fc98b97b20e1639e0fb27d61f9471709184698ec6163b58df6a`
  (`.claude-work/manifests/implementation_v1.sha256`).
- Trial packaging verified: `tar -czf` of `dflow_calc.c` alone yields an
  archive with exactly one regular file and no directories (trial deleted).

## 9. Remaining risks

- **Official course VM check NOT performed** — the VM is not accessible from
  this machine. The binding environment is gcc/Linux; local evidence is a
  Clang-based (zig cc) build with identical flags plus strict C99 source.
  Residual risk is low (no extensions, no platform APIs) but nonzero and
  must be closed by building in the VM with the original makefile before
  submission.
- ASan/Valgrind not run (above). Heap-error/leak coverage rests on UBSan
  runs, the validator's harness lifecycle checks, and code review of the
  ownership scheme.
- A finite suite cannot prove correctness; see validation report for the
  concrete evidence and its limits.

## 10. Submission

Final archive created: **`hw3_209233204_318829249.tar.gz`** — IDs taken from
the prior course submissions (`HW1/hw1_209233204_318829249.tar.gz`,
`HW2/hw2_209233204_318829249.tar.gz`), same order. Command used:

```
tar -czf hw3_209233204_318829249.tar.gz dflow_calc.c
```

Verified: exactly one regular file `dflow_calc.c`, no directories; the
archived content's SHA-256 equals the validated source hash
(`eb67999a…b58df6a`).

Deadline: 18 July 2026, 23:55. Archive contains the single file
`dflow_calc.c` — no directories, docs, tests, binaries, or helper files.
