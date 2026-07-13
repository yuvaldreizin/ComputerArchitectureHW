# HW3 Change Log

- Date/time: 2026-07-13 (times in local, UTC+3; work started ~08:50, implementation ~09:30).
- Environment: Windows 11 Enterprise 10.0.26200; Git Bash + PowerShell 5.1;
  Python 3.11.9; zig cc via `python -m ziglang` 0.16.0; **no** make/gcc/g++/WSL/Valgrind;
  git 2.54.0.windows.1. Full record: `.claude-work/environment.md`.

## Selected implementation file

**`dflow_calc.c`** (newly created — the project contained only the skeleton
`dflow_calc-skeleton.c`, which was left untouched and copied to
`.claude-work/baseline/`).

Why C and not C++: the supplied skeleton is a `.c` file, the assignment PDF
(p.4, item 2) names `dflow_calc.c` as the skeleton to replace, and the
makefile auto-detects the language from whichever single file exists
(makefile:21-23). No pre-existing student work existed to preserve — the
skeleton contains only empty stubs.

## Files created (NONE of these belong in the submission archive)

| Path | Purpose |
|---|---|
| `dflow_calc.c` | **The submission file** — the only file to submit |
| `.claude-work/baseline/dflow_calc-skeleton.c` | Pristine copy of the skeleton |
| `.claude-work/manifests/supplied_files.sha256` | SHA-256 freeze of all 13 supplied files |
| `.claude-work/manifests/validator_contract.sha256` | Hash of the frozen validator contract |
| `.claude-work/manifests/implementation_v1.sha256` | Hash of dflow_calc.c as validated |
| `.claude-work/environment.md` | Environment record |
| `.claude-work/official/CompArch-hw3.pdf` (+ `pdf_text.txt`, `orig/`) | Official PDF + original assignment bundle recovered from `../CompArchTests.zip` |
| `.claude-work/GUARD_CANARY.txt` | Decoy for the validator access-guard probe |
| `.claude/agents/hw3-black-box-validator.md` | Persistent source-blind validator agent definition |
| `docs/assignment_contract.md` | Normalized contract with file:line references |
| `docs/changes.md` | This file |
| `docs/implementation_report.md` | Implementation report |
| `docs/validation_report.md` | Written by the validator |
| `validation/validator_contract.md` | Frozen behavioral contract (SHA-256 `8837…41b6`) |
| `validation/private/**` | Validator-owned hidden suite (129 files; NOT inspected by the lead) |
| `validation/public/**` | Validator public plan, access log, summaries |
| `validation/fixtures/**` | Community test fixtures extracted from `../CompArchTests.zip` (solution sources/binaries explicitly excluded from extraction) |
| `validation/work/stage/` | Source-free staging dir (exe, objects, header) for validation |
| `dflow_calc.exe`, `dflow_calc.o`, `dflow_main.o`, `dflow_calc_ubsan.exe` | Local build artifacts |

## Files modified

Only `dflow_calc.c` (created, then two same-session refinements before any
validation ran — see below). **No supplied file was modified**: verified by
`sha256sum -c .claude-work/manifests/supplied_files.sha256` → all 13 OK
(header, driver, makefile, skeleton, 5 example files, 4 `__MACOSX` entries).

## Implementation changes, function by function

Baseline: skeleton stubs returning `PROG_CTX_NULL` / `-1` / `0`.

- **`ProgAnalysis` (new private struct)** — per-context results: `numOfInsts`,
  `src1Dep[]`, `src2Dep[]`, `depth[]`, `progDepth`. The opaque `ProgCtx` is a
  pointer to it; no globals, so contexts are independent.
- **`analyzeProg`** — validates inputs (NULL arrays with nonzero count →
  `PROG_CTX_NULL`); allocates the context and three int arrays (any partial
  failure released via `freeProgCtx`, which tolerates NULL members); empty
  trace returns a valid context with `progDepth==0` and no arrays; single
  commit-order pass maintaining `latestWriter[32]` (init −1): for each
  instruction, resolve both source producers from the pre-instruction table,
  store deps, compute `depth = max(ready1, ready2)` where
  `ready_k = completion(dep_k)` or 0 for Entry, update
  `progDepth = max(progDepth, depth + latency)`, and only then record the
  destination writer. Guards for non-conforming input only: opcode ≥ 32 →
  latency 0; src ≥ 32 → Entry; dst outside 0..31 → write ignored.
- **`freeProgCtx`** — NULL-tolerant; frees three arrays + struct.
- **`getInstDepth`** — −1 on NULL ctx or index ≥ numOfInsts, else `depth[i]`. O(1).
- **`getInstDeps`** — −1 (writing nothing) on NULL ctx, invalid index, or NULL
  out-pointer; else writes both deps, returns 0. O(1).
- **`getProgDepth`** — −1 on NULL ctx, else `progDepth`. O(1).

Same-session refinements (pre-validation): (1) replaced unguarded producer
latency lookups with the `INST_LATENCY(idx)` guarded macro so producer-side
lookups get the same opcode-range guard as the current instruction;
(2) added `#undef INST_LATENCY` after the analysis loop.

Precise change description: the submission file vs. skeleton is the entire
file content of `dflow_calc.c` as created above (the skeleton had empty
stubs; every function body is new). SHA-256 of the validated version:
`eb67999a73a61fc98b97b20e1639e0fb27d61f9471709184698ec6163b58df6a`.

## Submission reminder

The course archive must contain **exactly one file, `dflow_calc.c`** — none
of the documentation, tests, validator files, reports, binaries, or logs
listed above.

Final archive `hw3_209233204_318829249.tar.gz` was created on 2026-07-13
(IDs sourced from the HW1/HW2 submission archives in this repo, same order)
and verified to contain exactly one regular file whose SHA-256 matches the
validated `dflow_calc.c`.
