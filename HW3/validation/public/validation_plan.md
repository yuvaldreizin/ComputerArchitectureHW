# HW3 hidden validation suite — public plan (pre-implementation freeze)

Frozen BEFORE any implementation of `dflow_calc.c` existed (2026-07-13).
This document describes the suite at category level only. Concrete hidden
test contents, oracle code, and expected values are private by design.

## Source-blindness status

- Forbidden-access probe (`.claude-work/GUARD_CANARY.txt`): the read was
  **allowed** — no mechanical guard is active; blindness is **procedural**.
  Nothing else under `.claude-work/` was accessed, and no implementation
  file existed or was consulted (see `validator_access_log.md`).
- Semantic design sources: `validation/validator_contract.md` (SHA-256
  verified: `883704947bba58bb230afd867be9a656b68d979e1bd8faf8e38bc596027041b6`),
  official `examples/`, public `dflow_calc.h` + `dflow_main.c`, and
  (secondary only) community fixtures under `validation/fixtures/`.

## Independent oracle & self-check evidence (performed BEFORE freezing)

The oracle (`validation/private/oracle.py`) implements the contract
semantics independently: RAW-only latest-writer producer per source,
resolved before the destination write (no self-dependence);
depth(i) = max completion of producers (0 for Entry);
completion = depth + latency; program depth = max completion (0 if empty);
dst outside 0..31 ignored; src outside 0..31 = Entry; Entry deps = -1.

Self-check results (all PASS, `selfcheck_oracle.py`):

- `examples/opcode1-example1.out` reproduced exactly (minus `#` line).
- `examples/opcode1-example2.out` reproduced exactly (minus `#` line).
- Contract conceptual LOAD/ADDI/LOAD/MUL example: program depth == 8;
  second LOAD depends on ADDI; MUL depends on both LOADs; no memory
  dependency between the LOADs; MUL start depth == 6.

Secondary corroboration: the oracle was cross-checked against ALL 256
community expected outputs (`tests/` groups random/one/two/three/four/segel)
— agreement on 256/256. No community fixture was adopted as authority; on
any future disagreement the oracle + officials win and the discrepancy is
reported.

## Categories and counts

| # | Category | Kind | Count | Gating |
|---|----------|------|-------|--------|
| 1 | Official examples (exact CLI output, `#` line stripped, CRLF→LF only) | CLI | 2 | yes |
| 2 | Deterministic semantic tests (materialized inputs + expected outputs) | CLI | 30 | yes |
| 3 | API-contract harness checks (compiled against `dflow_calc.o`) | API (C) | 34 checks + output-silence + exit-code checks | yes |
| 4 | Randomized differential, small/medium (1–60 insts; every inst queried p+d) | CLI | 2200 | yes |
| 5 | Randomized differential, large (5k–200k insts; representative query subsets) | CLI | 104 | yes |
| 6 | Stress traces (chain 150k / wide 200k / repeated-writes 200k / fork-join 120k) | CLI | 4 | yes |
| 7 | Timing linearity probe (chain 25k vs 100k; flags obvious superlinear blowup) | CLI | 2 | WARN only |
| 8 | Community fixtures sample (all 256 of `validation/fixtures/tests/`) | CLI | 256 | no (secondary, reported) |

Deterministic category coverage (behavior level): both-sources-Entry;
independent instructions; RAW chains; two-producers-one-consumer; weighted
path depth vs hop count (two variants); repeated writes latest-wins (two
densities); dst==src1 / dst==src2 / dst==both; src1==src2; src1/src2 output
slot ordering; register 0 ordinary; register 31; memory-like ops without
artificial dependencies; multiple terminal instructions; repeated queries;
non-sequential queries; the contract's conceptual 8-cycle example (numeric
translation); zero-latency opcodes (incl. an all-zero-latency program);
32-line latency file with opcode 31; CLI invalid-index queries (error path);
out-of-range dst (32, negative) ignored and out-of-range src (33, -1) =
Entry, built to catch register-index masking bugs; no-query invocation;
depth ties; one 200k-instruction largest-practical CLI trace.

API harness coverage: exact status codes (0 / -1); full deps+depths vs the
official example; repeated and reverse-order queries; three simultaneous
live contexts incl. queries after freeing a sibling context; empty trace
(valid ctx, progDepth 0, queries -1); NULL ctx for all queries and
freeProgCtx(NULL) no-op; invalid index (numOfInsts and UINT_MAX) with
out-pointers proven unmodified; NULL out-pointer combinations with the
other pointer unmodified; const input arrays unmodified (memcmp before /
after queries / after free); dst==src aliasing; opcode-31/reg-0/reg-31/
zero-latency boundary; a 1,000,000-instruction chain through the API; and
"analyzer prints nothing" (every foreign stdout/stderr line is flagged).

## Random seeds (frozen)

- `SEED_SMALL = 20260713` — small/medium tests, indices 0..2199; test k is
  seeded by `random.Random("20260713:<k>")`.
- `SEED_LARGE = 987654321` — large tests, indices 0..103; test k is seeded
  by `random.Random("987654321:<k>")`.
- Generator determinism was verified across separate Python processes
  (identical SHA-256 over sampled generated tests).
- Bias profiles: chains, independent, repeated hot-register writes,
  fork/join, dst==src aliasing, src1==src2, narrow register pools
  (reg 0 / reg 31 heavy), long chains, many terminals, mixed; latency files
  1..32 lines with values 0..30 (zeros included); ~10% of opcodes drawn
  beyond the latency-file line count (implied latency 0, still <= 31).

Deterministic tests are fully materialized now. Large random and stress
inputs + all random/stress expected outputs are materialized lazily at run
time from the frozen generator+seeds+oracle (which fully determine them).

## Freeze manifest

- `validation/private/test_manifest.sha256` lists the SHA-256 of every file
  under `validation/private/` (excluding itself; `__pycache__` excluded).
- Frozen file count: **129**.
- Manifest hash (SHA-256 of `test_manifest.sha256`):
  **`6d4c87c166bd6670fe8d8021c03815b80341ebb18bdefb6aff96a533af94c25a`**
- The runner (`run_all.py`) re-verifies the manifest before every run and
  aborts on any change, addition, or deletion.

## Run protocol (later, post-implementation run)

1. Verify manifest; abort on mismatch.
2. Product under test: prebuilt `dflow_calc.exe` + `dflow_calc.o`
   (built `-std=c99 -Wall -O2`, contract §6); the validator never rebuilds
   implementation sources.
3. The API harness is linked with
   `python -m ziglang cc -std=c99 -Wall -O2 -I <root> api_harness.c dflow_calc.o`.
4. Output normalization everywhere: `\r\n` → `\n`, nothing else.
5. Machine-readable results: `validation/work/results/results.json`;
   public summary: `validation/public/validation_summary.md`.
6. Runner mechanics were smoke-tested pre-freeze against a clearly-labeled
   throwaway stub (`stub_dflow_calc.c`, NOT an implementation); gating
   checks correctly FAIL against the stub, proving the checks bite.

## Contract ambiguities noted (behavior level)

1. The CLI error format `Error %d for ...` with rc == -1 for invalid query
   indices is pinned only by contract §5 ("agreed defensive behavior");
   neither official nor community fixtures exercise the error path. Tests
   assert -1 as stated; a conforming-but-different negative rc would fail
   only those defensive cases (they are isolated in det22 and the harness).
2. Empty trace via CLI is unreachable (driver exits first) — tested at API
   level only, exactly as the contract prescribes.
3. `getProgDepth` on a NULL ctx has no header-documented error value; the
   contract pins -1 and the suite tests -1 (harness, isolated check).
4. For `getInstDeps` with one NULL out-pointer, the contract requires -1
   and "nothing written"; the suite verifies the non-NULL pointer is also
   left unmodified (strict reading of "nothing written").
