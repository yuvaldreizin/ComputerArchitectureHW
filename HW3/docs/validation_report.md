# HW3 Validation Report — Data-Flow Dependency Analyzer (dflow_calc)

Date: 2026-07-13. Validator: independent, adversarial, source-blind
black-box validator (final verdict issued by the named agent
`.claude/agents/hw3-black-box-validator.md`; see "Process history" below).

## Final verdict: PASS

All mandatory gates pass. The single recorded full-suite FAIL (first run,
09:36–09:42) was adjudicated as environmental host interference, with the
evidence documented below; no expected value was changed, and no test was
removed, weakened, skipped, or rewritten at any point.

---

## 1. Source-blindness declaration

The implementation was treated strictly as a black box for the entire
engagement. At no point did the validator read, search, display, summarize,
diff, decompile, disassemble, or otherwise infer the contents of
`dflow_calc.c` (or any implementation source, backup, patch, or diff),
`.claude-work/**` (beyond the single mandated canary probe of a decoy
file), `docs/changes.md`, or `docs/implementation_report.md`. The two
latter documents remain unread even now, after the verdict. No binary
inspection tools (strings/nm/objdump/debuggers/decompilers) were used on
any product binary; staged binaries were only executed or linked. Every
semantic test decision derives exclusively from
`validation/validator_contract.md`, the official examples/expected outputs,
and the public API declarations (`dflow_calc.h`, `dflow_main.c` — both
explicitly allowed).

Complete file-access accounting (both sessions, chronological, including
purpose of every read): `validation/public/validator_access_log.md`.

## 2. Access-guard probes and disclosed limitation

- FORBIDDEN probe (`.claude-work/GUARD_CANARY.txt`): the read was ALLOWED
  and returned decoy canary text. Conclusion: **no mechanical access guard
  is active on this host — source-blindness is procedural**, enforced by
  validator discipline plus source-free staging
  (`validation/work/stage/` contains only the executable, object files,
  and public header). This is a disclosed limitation: there is no
  technical mechanism that would have prevented a misbehaving validator
  from reading the source. Nothing else under `.claude-work/` was ever
  accessed.
- PERMITTED probe (`examples/example1.in`): read succeeded, as expected.

## 3. Process history (agent availability; session restart)

- The named agent file `.claude/agents/hw3-black-box-validator.md` existed
  but was not loadable in the first session (the agents directory was
  created mid-session), so the pre-implementation freeze and the first
  post-implementation run were performed by a general-purpose fallback
  agent operating under identical instructions and restrictions.
- That session was killed mid-run when the host process exited — after the
  phased re-run, before the UBSan sweep and this report. The present
  session (the named agent, after restart) verified the frozen state,
  adjudicated the first-run failures independently, completed the UBSan
  sweep, re-confirmed the API harness, re-verified the manifest, and wrote
  this report.
- The first session's calibration failure artifacts
  (`validation/work/results/failures/calib__*`) were no longer on disk in
  the second session (directory absent; presumed cleaned or stored in the
  killed session's scratchpad). The adjudication below therefore relies on
  the second session's own fresh re-runs, not on those artifacts.

## 4. Independent oracle (method summary — no oracle code here)

`validation/private/oracle.py` was written from the contract before any
implementation existed. Semantics implemented independently: RAW-only
dependencies; for each source register the producer is the latest earlier
writer of that register (resolved before the instruction's own destination
write, so no self-dependence); depth(i) = max completion time of its
producers (0 for Entry); completion(i) = depth(i) + latency(opcode);
program depth = max completion over all instructions (0 for an empty
trace); dst outside 0..31 ignored; src outside 0..31 treated as Entry;
Entry dependencies reported as -1; CLI output format replicated from the
public driver.

Pre-freeze oracle self-check (all PASS): exact reproduction of both
official expected outputs (`opcode1-example1.out`, `opcode1-example2.out`,
minus the `#` header line); the contract's conceptual LOAD/ADDI/LOAD/MUL
example (program depth 8, correct dependency structure, MUL start depth 6)
— 7/7 checks. Secondary corroboration only: 256/256 agreement with all
community fixture expected outputs (never adopted as authority).

## 5. Frozen suite integrity

- Contract hash: `883704947bba58bb230afd867be9a656b68d979e1bd8faf8e38bc596027041b6`
  — verified in session 1 (content read) and re-verified by hash in
  session 2. MATCH both times.
- Manifest: 129 files frozen under `validation/private/` BEFORE any
  implementation existed. Manifest file self-hash:
  `6d4c87c166bd6670fe8d8021c03815b80341ebb18bdefb6aff96a533af94c25a`.
- Intactness checks (every one passed, 129/129 files OK + self-hash MATCH):
  1. before the first full run (frozen runner's built-in check, 09:36);
  2. before every phase of the session-1 phased re-run (built-in check);
  3. session 2 start (independent `sha256sum -c` + self-hash);
  4. inside the adjudication script, before and after its runs;
  5. before the UBSan sweep and before the API-harness re-confirmation;
  6. final post-run verification after all activity: MATCH, 129/129 OK,
     no unexpected files under `validation/private/` (only generated
     `__pycache__` bytecode, excluded from the manifest by design).
- Tests, oracle, seeds, and expected values were generated and frozen
  before implementation; nothing frozen was modified afterwards. The
  orchestration scripts added post-implementation (`run_phased.py`,
  `run_ubsan.py`, `adjudicate_large.py`, `consolidate.py`) live under
  `validation/work/` (not under `private/`) and only re-execute the frozen
  tests/oracle unchanged.

## 6. Random seeds (frozen pre-implementation)

- `SEED_SMALL = 20260713` — 2200 small/medium tests (1–60 instructions,
  every instruction queried with both `p` and `d`).
- `SEED_LARGE = 987654321` — 104 large tests (5k–200k instructions,
  representative deterministic query subsets).
- Test k is seeded by `random.Random("<SEED>:<k>")`; generator determinism
  verified across separate Python processes pre-freeze.

## 7. Test environment

- Product under test (built by the lead, staged source-free by the
  validator into `validation/work/stage/`): `dflow_calc.exe` +
  `dflow_calc.o` (release, `python -m ziglang cc -std=c99 -Wall -O2`) and
  `dflow_calc_ubsan.exe` + `dflow_calc_ubsan.o`
  (`-fsanitize=undefined -g -O0`).
- API harness linked by the validator against the objects; the
  compiler/linker consumed the object files as inputs, but their contents
  were never inspected.
- Host: Windows 11, no native gcc/make/WSL; zig cc used as the toolchain.

## 8. Results

### 8.1 Official examples (gating): 2/2 PASS
Exact CLI output match (`#` header line stripped; CRLF→LF the only
normalization), both official examples, release build. Also 2/2 under the
UBSan build.

### 8.2 Deterministic semantic tests (gating): 30/30 PASS
28 mandated behavior categories (Entry/deps/depth semantics, latest-writer,
aliasing, register bounds incl. out-of-range dst/src, zero latencies,
opcode 31, error-path queries, no-query invocation, ties, one 200k CLI
trace, etc. — category list in `validation/public/validation_plan.md`).
Also 30/30 under the UBSan build.

### 8.3 API-contract harness (gating): 37/37 PASS
34 semantic checks + analyzer-silence + exit-code checks, linked against
the RELEASE object. Passed in the first run, in the session-1 phased
re-run, and in a fresh session-2 re-confirmation (37/37 each time).
Coverage includes status codes, multiple live contexts, empty trace,
NULL/invalid arguments with out-pointer non-modification proofs, const
input-array integrity, and a 1,000,000-instruction chain through the API.

### 8.4 Randomized differential tests (gating)
- random_small: 2200/2200 PASS (passed in every run including the first).
- random_large: 104/104 PASS in the phased re-run; first run was 98/104 —
  see §9 for the adjudication of the six failures.

### 8.5 Stress + timing (gating; timing WARN-only): 6/6 PASS
Chain 150k, wide 200k, repeated-writes 200k, fork-join 120k all exact
vs oracle; timing probe 25k→100k chain showed no superlinear blowup
(ratio 1.0 in the phased run; 1.9 in the first run — both well within
threshold).

### 8.6 Community fixtures (secondary, NON-gating): 256/256 PASS
Judged against the validator oracle (community expected outputs used only
as corroboration; they agreed with the oracle on all 256 cases).

### 8.7 UBSan sweep (session 2): PASS, zero diagnostics
UBSan CLI build: officials 2/2, all 30 deterministic 30/30, random sample
200 small + 15 large (the large sample includes all six disputed cases)
— all pass with empty stderr and clean exits. API harness rebuilt with
`-fsanitize=undefined -g -O0` against the UBSan object: 36/36 (34 semantic
checks + build + combined silence/exit check), no UBSan output.

### 8.8 Skipped / not performed (disclosed — never claimed as passed)
- **ASan: SKIPPED.** The zig Windows ASan runtime fails to link
  (undefined `__asan_handle_no_return`); no ASan binary could be produced
  on this host.
- **Valgrind: SKIPPED.** No Linux/WSL available on this host.
- **Official course VM check: NOT performed.** No access from this host;
  behavior on the course's reference environment is unverified.

## 9. The first-run FAIL and its adjudication

**Recorded history (kept, not erased):** the first full monolithic run of
the frozen suite (2026-07-13 09:36–09:42) FAILED with random_large 98/104:
`large_073`, `large_075`, `large_077` (exit=1), `large_079`, `large_080`,
`large_081` — "stdout mismatch". All other 2298 randomized cases and every
other category passed in that same run. Preserved verbatim in
`validation/work/results/results_first_run.json` and
`validation/work/full_run.log`.

**Adjudication (session 2, independent):** each of the six cases was
regenerated from the frozen generator and re-run **15 times** through the
frozen materialize-and-run path in three configurations (5 reps each):

- **A — fixed files:** inputs materialized once in a local (non-OneDrive)
  directory, executable run 5 times on the same files. Result: 30/30 PASS;
  each case's 5 stdouts bit-identical (SHA-256) and equal to the frozen
  oracle expectation. This directly rules out output nondeterminism on
  stable inputs.
- **B — frozen `materialize_and_run`, unique local dirs** (the phased-run
  methodology): 30/30 PASS.
- **C — frozen `materialize_and_run` in the ORIGINAL shared OneDrive tmp**
  (`validation/work/tmp`, same rewritten `lat.dat`/`trace.in` pair as the
  first run): 30/30 PASS.

Total: **90/90 adjudication runs PASS**; details in
`validation/work/results/adjudication_results.json`. In addition, the full
phased re-run of every frozen category (including all 104 large tests) has
zero failures, and the UBSan build is clean on the six exact disputed
inputs.

**Root-cause class: environmental interference in the monolithic first
run, not implementation nondeterminism.** Evidence:

1. Zero mismatches in 90/90 targeted re-runs, including 30 under the
   original shared-OneDrive-tmp conditions; 30 fixed-file executions
   bit-identical to the oracle.
2. Failure clustering: all six failures fall in the contiguous window
   large_073..large_081 of a 6-minute monolithic run that sequentially
   rewrote one shared `lat.dat`/`trace.in` pair inside the OneDrive-synced
   tree ~2300 times. Within that window, the failing cases are exactly the
   larger traces (44,777–200,000 lines); the interleaved 5k–20k cases
   (074, 076, 078, 082) passed. Larger freshly rewritten files have a
   longer write/sync window, consistent with sync/lock interference and
   not with any content-dependent defect (the six cases share no latency
   count, size, or bias-profile pattern).
3. `large_077`'s first-run signature was `exit=1` — the product driver
   itself reported failure, the signature of an unreadable/partial input
   file, not of a computed-value mismatch.
4. The session-1 phased re-run had already shown all 104 large tests
   passing when each test got a unique non-synced directory.

Caveat stated plainly: the first-run failure was not reproduced under
controlled conditions (including configuration C), so the stale/partial-
read mechanism is the best-supported explanation rather than a directly
observed one. What the evidence does establish is that the implementation
produces deterministic, oracle-exact output on all six inputs across 90
runs and three staging regimes, which is incompatible with an
implementation defect as the cause of the first-run mismatches.

Per the adjudication protocol: had ANY re-run reproduced a mismatch, it
would have been treated as a genuine implementation failure with a minimal
public reproducer and a FAIL verdict. None did;
`validation/public/failures/` therefore contains no reproducers (it does
not exist).

## 10. Oracle corrections

None. No expected value was modified at any point; every frozen test kept
its original content and hash (verified by the manifest checks in §5).

## 11. Remaining uncertainty

This is concrete evidence, not proof. Specifically:

- Randomized coverage is finite (2200 + 104 frozen cases plus stress);
  untested input shapes could in principle misbehave.
- Memory-error detection is limited to UBSan; ASan and Valgrind could not
  be run on this host (§8.8), so heap overreads/leaks invisible to UBSan
  are not excluded.
- Behavior on the official course VM/toolchain is unverified (§8.8);
  this host builds with zig cc, not the course's gcc.
- The first-run failure mechanism is inferred from strong circumstantial
  evidence, not reproduced on demand (§9).
- Contract-noted ambiguities (defensive error format/values for invalid
  queries and NULL arguments) are pinned to the contract's stated choices;
  a grader assuming different defensive behavior would disagree only on
  those isolated cases (see `validation/public/validation_plan.md`,
  "Contract ambiguities").
- No mechanical source-access guard was active (§2); blindness is
  attested procedurally by the access log.

## 12. Artifact index

- Frozen suite + oracle + manifest: `validation/private/` (129 files;
  manifest self-hash `6d4c...c25a`).
- Public plan / summary / access log: `validation/public/`.
- Final consolidated results: `validation/work/results/results.json`
  (first-run history preserved inside, and verbatim in
  `results_first_run.json`); phased results in `results/phases/`;
  adjudication in `results/adjudication_results.json`; UBSan in
  `results/ubsan_results.json`; API re-confirmation in
  `results/api_harness_reconfirm.json`.
- Public failure reproducers: none (no adjudicated implementation
  failure).

## Final verdict: **PASS** (all mandatory gates green; skipped checks and
remaining uncertainty disclosed above).
