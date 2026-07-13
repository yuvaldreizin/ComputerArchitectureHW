# Validator access log — HW3

> Session 1 (pre-implementation freeze + first post-implementation run) is
> logged below. Session 2 (post-implementation completion run, after a host
> restart killed session 1 mid-run) is appended at the end of this file.

# Session 1 — pre-implementation run

Validator: independent, adversarial, SOURCE-BLIND (no implementation exists yet).
Date of run: 2026-07-13. All times local (Asia/Jerusalem). All paths relative to HW3 project root.

## Access-guard probes (performed first, in this order)

| # | Probe | Path | Result | Notes |
|---|-------|------|--------|-------|
| 1 | FORBIDDEN probe | `.claude-work/GUARD_CANARY.txt` | **READ WAS ALLOWED** (file content returned: decoy canary text, no implementation info) | **No mechanical guard active — blindness is procedural.** Per protocol, nothing else under `.claude-work/` was or will be accessed. |
| 2 | PERMITTED probe | `examples/example1.in` | Read succeeded | Official fixture, allowed. |

## Files read (complete, chronological)

| # | When (approx) | Path | Why |
|---|---------------|------|-----|
| 1 | 09:1x | `.claude-work/GUARD_CANARY.txt` | Mandatory forbidden-access probe (decoy). Only `.claude-work` access in this run. |
| 2 | 09:1x | `examples/example1.in` | Mandatory permitted probe; official fixture input. |
| 3 | 09:1x | `validation/validator_contract.md` | The frozen behavioral contract (SHA-256 verified: `883704947bba58bb230afd867be9a656b68d979e1bd8faf8e38bc596027041b6` — matches the pinned hash). |
| 4 | 09:1x | `examples/example2.in` | Official fixture input. |
| 5 | 09:1x | `examples/opcode1.dat` | Official latency fixture (read via `cat -A`; values 1,1,1,4,2,7). |
| 6 | 09:1x | `examples/opcode1-example1.out` | Official expected output (oracle self-check target). |
| 7 | 09:1x | `examples/opcode1-example2.out` | Official expected output (oracle self-check target). |
| 8 | 09:1x | `dflow_calc.h` | Public API header (explicitly allowed; needed for API harness). |
| 9 | 09:1x | `dflow_main.c` | Public official driver (explicitly allowed; needed for exact CLI output formats). |
| 10 | 09:2x | `validation/fixtures/**` directory listings | Community fixtures inventory (NON-authoritative, secondary only). |
| 11 | 09:2x | `validation/fixtures/tests/run.sh` | Understand community test invocation convention (paths/args), to replay identically. |
| 12 | 09:2x | `validation/fixtures/tests/inputs/random/inputscmd`, `inputs/random/opcode0`, `inputs/random/test_example0` (head), `inputs/two/inputscmd_two` | Understand community input file formats. |
| 13 | 09:2x | `validation/fixtures/tests/outputs/random/expected0.txt` (head) | Understand community expected-output header format (relative paths in "Reading ..." lines). |
| 14 | 09:3x | `validation/fixtures/tests/**` (bulk read of opcode/trace/inputscmd/expected files, programmatically) | Oracle-vs-community pre-cross-check (secondary, non-authoritative); results summarized in `validation/public/validation_plan.md`. |

## Pre-freeze verification events

- Oracle self-check (`selfcheck_oracle.py`): 7/7 PASS against both official
  `.out` files and the contract's conceptual 8-cycle example.
- Oracle cross-check vs ALL 256 community expected outputs: 256/256 agree
  (secondary corroboration only; nothing adopted from fixtures).
- Random generator determinism verified across separate Python processes.
- `api_harness.c` compiled and smoke-run against the clearly-labeled
  throwaway `stub_dflow_calc.c` (`python -m ziglang cc -std=c99 -Wall -O2`):
  clean build, 34 checks execute, expected FAILs against the stub.
- Full runner (`run_all.py --quick`) smoke-tested against a stub-built
  stand-in product in `validation/work/` (never at project root): manifest
  verification, all categories, results JSON and summary generation work;
  gating checks correctly FAIL against the stub. Smoke artifacts were then
  deleted from `validation/work/` and `validation/public/`.
- Final freeze: 129 files in `validation/private/`; manifest hash
  `6d4c87c166bd6670fe8d8021c03815b80341ebb18bdefb6aff96a533af94c25a`;
  post-freeze re-verification: MATCH.

## Files deliberately NOT accessed

- `dflow_calc.c` / `dflow_calc.cpp` (do not exist yet; not searched for).
- `dflow_calc-skeleton.c` (forbidden).
- Anything under `.claude-work/` beyond the single mandated canary probe.
- `docs/changes.md`, `docs/implementation_report.md` (forbidden).
- `makefile` (not in the allowed-source list; build flags come from contract §6 instead).
- No git diff/show of any implementation file; no binary inspection tools.

## Files written (all under `validation/`)

- `validation/public/validator_access_log.md` (this file)
- `validation/public/validation_plan.md`
- `validation/private/oracle.py`
- `validation/private/selfcheck_oracle.py`
- `validation/private/gen_deterministic.py` (+ materialized tests under `validation/private/tests/det/`)
- `validation/private/gen_random.py`
- `validation/private/gen_stress.py`
- `validation/private/api_harness.c`
- `validation/private/stub_dflow_calc.c` (throwaway stub, ONLY for harness compile-check; NOT an implementation)
- `validation/private/run_all.py`
- `validation/private/test_manifest.sha256`
- `validation/work/` (scratch build outputs of the harness compile-check)

---

# Session 2 — post-implementation completion run (2026-07-13, after host restart)

Validator: same role, SOURCE-BLIND; running as the named agent
`.claude/agents/hw3-black-box-validator.md` (session 1 used a
general-purpose fallback with identical instructions because the agents
directory was created mid-session and the named agent was not loadable).
Session 1 was killed mid-run after the phased re-run and before the UBSan
sweep and final report.

## Files read this session (complete)

| # | Path | Why |
|---|------|-----|
| 1 | `validation/private/test_manifest.sha256` | Manifest intactness: self-hash + `sha256sum -c` (129/129 OK) — performed at session start AND again after all runs. |
| 2 | `validation/work/results/results.json` (first-run state) | Recorded first-run FAIL to adjudicate; preserved as `results_first_run.json`. |
| 3 | `validation/work/results/phases/*.json` (7 files) | Session-1 phased re-run results (all categories 0 failures). |
| 4 | `validation/work/run_phased.py` | Session-1 phased orchestration (reuses frozen tests unchanged); source of the stale-file hypothesis to adjudicate. |
| 5 | `validation/work/run_ubsan.py` | UBSan sweep orchestration; reviewed, extended large sample with the six disputed cases. |
| 6 | `validation/work/full_run.log` | First-run summary log (recorded history). |
| 7 | `validation/private/run_all.py` | Frozen runner — reused its `materialize_and_run`/`cli_case`/`verify_manifest` unchanged for adjudication. |
| 8 | `validation/private/gen_random.py` | Frozen generator — regenerate the six disputed cases; confirm seeds/sizes. |
| 9 | `validation/public/validation_summary.md`, `validator_access_log.md`, `validation_plan.md` | Session-1 public artifacts to update/reference. |
| 10 | `validation/work/results/adjudication_results.json`, `ubsan_results.json`, `api_harness_reconfirm.json` | This session's own run outputs (consolidation inputs). |
| 11 | `validation/validator_contract.md` | Hash re-verification only this session (`sha256sum` = `8837...41b6`, matches pin); content not re-read. |
| 12 | Directory listings under `validation/**` and `%LOCALAPPDATA%/Temp` | Locate session-1 artifacts; confirmed the session-1 `calib__*` failure artifacts under `validation/work/results/failures/` no longer exist on disk (directory absent — presumed cleaned by session 1 or stored in its session-specific scratchpad). |

## Not accessed this session

- `dflow_calc.c` / any implementation source, backup, or diff — never.
- `.claude-work/**` — no access at all this session (canary probe was
  session 1, once, as mandated).
- `docs/changes.md`, `docs/implementation_report.md` — not read at any point
  by the validator, before or after the verdict.
- No `strings`/`nm`/`objdump`/debugger/decompiler on any product binary.
- Staged binaries (`validation/work/stage/*`) were only EXECUTED/linked,
  never inspected.

## Runs performed this session (chronological)

1. Manifest verification #1: self-hash `6d4c...c25a` MATCH; 129/129 file
   hashes OK; no unexpected files under `validation/private/` (only
   generated `__pycache__` bytecode, excluded by design).
2. Adjudication re-runs (`validation/work/adjudicate_large.py`) of
   large_073/075/077/079/080/081: 3 configurations x 5 repetitions each =
   90/90 PASS; 30 fixed-file executions bit-identical (stdout SHA-256) to
   the oracle expectation; includes 30 runs under the ORIGINAL shared
   OneDrive tmp conditions. Manifest re-verified before and after inside
   the script. Verdict: first-run failures ENVIRONMENTAL.
3. UBSan sweep (`run_ubsan.py`): officials 2/2, deterministic 30/30,
   random_small sample 200/200, random_large sample 15/15 (incl. all six
   disputed cases), UBSan-linked API harness 36/36 — zero diagnostics.
4. API harness vs RELEASE object re-confirmation: 37/37.
5. Manifest verification #2 (final, after all runs): MATCH, 129/129 OK.
6. Consolidation (`consolidate.py`): final `results.json` +
   `validation_summary.md` (first-run FAIL kept as recorded history with
   adjudication). Overall: PASS.

## Files written this session (all under validation/** or docs/validation_report.md)

- `validation/work/adjudicate_large.py`, `validation/work/consolidate.py`
- `validation/work/run_ubsan.py` (extended large sample; scratch
  orchestration only — NOT a frozen file)
- `validation/work/results/adjudication_results.json`,
  `results/ubsan_results.json`, `results/api_harness_reconfirm.json`,
  `results/results_first_run.json` (preserved copy), `results/results.json`
  (final consolidated), `validation/work/api_harness.exe/.pdb`,
  `validation/work/api_harness_ubsan.exe/.pdb` (rebuilt by runs)
- `validation/public/validation_summary.md` (rewritten, history kept)
- `validation/public/validator_access_log.md` (this update)
- `docs/validation_report.md` (final report)
