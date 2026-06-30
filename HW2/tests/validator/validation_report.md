# HW2 cacheSim — Blind Validation Report

Validator: blind black-box validator (cache-validator charter).
Date: 2026-06-30.
Source of truth: `.claude/HW2_CACHE_SPEC.md` + `examples/`. No implementation
source, notes, build logs, or any file under `%TEMP%` were read.

## Build status

- Toolchain: bundled zig clang (`g++`/`make` not installed).
- Command: `python -m ziglang c++ -std=c++11 -w -o cacheSim.exe cacheSim.cpp`
- Result: **SUCCESS** (exit 0). `cacheSim.exe` produced and present in project root.
- The binary is treated as an opaque black box invoked as
  `./cacheSim.exe <trace> <flags...>`.

### Output-byte handling

Windows stdout is CRLF (text-mode CRT translation). For every comparison the raw
binary stdout is CR-stripped (`\r` removed) and then required to match the
expected text **exactly**, including a single trailing `\n`, exactly one line, no
extra characters or debug text. Byte dumps (xxd) confirm the binary emits e.g.
`...AccTimeAvg=83.857\n` (single 0x0a) after CR-stripping, with no stray bytes.

## Independent oracle

`tests/validator/oracle.py` was written solely from the spec. It implements:
two-level inclusive write-back caches; true LRU (fill and hit both make MRU); one
L2 demand access per L1 miss; background L1->L2 writebacks that add no cycles and
are not demand/miss but DO mark the L2 line dirty and refresh it to MRU (spec §7
CRITICAL); L2 eviction invalidates the L1 copy for inclusion (§8); wr-alloc 0/1
behavior (§6.2/§6.3); fill-L2-then-L1 ordering on an L1+L2 miss (§8); and the
exact `L1miss=x.xxx L2miss=y.yyy AccTimeAvg=z.zzz` 3-decimal formatting with the
denominator-0 => 0.000 rule (§5).

The oracle independently reproduces all three official example outputs from the
spec rules alone (including example3's 0.833 which depends on the dirty-writeback
-makes-L2-MRU rule).

## Category 1 — Official examples (exact CR-stripped bytes)

| Example | Expected | Binary | Oracle | Result |
|---------|----------|--------|--------|--------|
| example1 | `L1miss=0.857 L2miss=0.917 AccTimeAvg=83.857` | match | match | PASS |
| example2 | `L1miss=1.000 L2miss=0.500 AccTimeAvg=31.000` | match | match | PASS |
| example3 | `L1miss=1.000 L2miss=0.833 AccTimeAvg=14.333` | match | match | PASS |

Binary vs example output files: 3/3 exact-byte match (one line, single trailing
`\n`). Oracle vs example output files: 3/3. **Category total: 6/6 PASS.**

## Category 2 — Deterministic hand tests A–G + formatting (spec §9)

All run against the binary; compared to the spec's stated expected output.

| Case | Trace | Expected | Binary | Result |
|------|-------|----------|--------|--------|
| A | `r 0x0` | `L1miss=1.000 L2miss=1.000 AccTimeAvg=13.000` | match | PASS |
| B | `r 0x0`×3 | `L1miss=0.333 L2miss=1.000 AccTimeAvg=5.000` | match | PASS |
| C | `r0; r4; r0` | `L1miss=1.000 L2miss=0.667 AccTimeAvg=9.667` | match | PASS |
| D | `w0; r0` (wa=1) | `L1miss=0.500 L2miss=1.000 AccTimeAvg=7.000` | match | PASS |
| E | `w0; r0` (wa=0) | `L1miss=1.000 L2miss=1.000 AccTimeAvg=13.000` | match | PASS |
| F | `w0; w4` (wa=1) | `L1miss=1.000 L2miss=1.000 AccTimeAvg=13.000` | match | PASS |
| G | `r0;r8;r0;r10;r8` | `L1miss=0.800 L2miss=0.750 AccTimeAvg=8.600` | match | PASS |

- Case F (dirty-L1-writeback must not inflate the L2 demand denominator):
  PASS — binary gives `L2miss=1.000`, not the wrong `0.667`.
- Case G (LRU-ordering guard, `r0` at step 3 keeps block 0, evicts block `0x8`):
  PASS.
- Formatting/newline exactness test: PASS. CR-stripped bytes for case A are
  exactly `L1miss=1.000 L2miss=1.000 AccTimeAvg=13.000\n` — exactly one newline
  (final char), each field exactly 3 decimals, exact field names
  (`L1miss`/`L2miss`/`AccTimeAvg`), single spaces, no extra characters; regex
  `^L1miss=\d+\.\d{3} L2miss=\d+\.\d{3} AccTimeAvg=\d+\.\d{3}$` matches.

Additional edge check (zero-denominator rule, §5): empty trace -> both binary and
oracle output `L1miss=0.000 L2miss=0.000 AccTimeAvg=0.000`. PASS.

**Category total: 8/8 PASS** (7 cases A–G + formatting). Oracle agrees with the
spec value on every A–G case.

## Category 3 — Randomized differential (binary vs independent oracle)

Configs are valid powers of two with `bsize>=2`, and for both levels
`size-bsize-assoc>=0` (numSets>=1). Traces use 4-byte-aligned addresses with a
small block-address space (forcing real evictions), mixing reads/writes, for both
`--wr-alloc 0` and `--wr-alloc 1`. Python `random` with fixed seeds (reproducible).

Primary run (`run_validation.py`, seed **1234567**):

- 2000 random configs/traces compared binary (CR-stripped) vs oracle.
- Result: **2000/2000 identical. 0 failures.**

Supplementary multi-seed stress (`extra_seeds.py`, wr-alloc balanced 50/50):

| Seed | Tests | Passed |
|------|-------|--------|
| 42 | 700 | 700 |
| 99999 | 700 | 700 |
| 271828 | 700 | 700 |

Supplementary total: **2100/2100 identical.**

**Randomized grand total: 4100/4100 identical, 0 failures.**

## Failing cases

None. No discrepancy was found between the binary and the spec-derived oracle,
the official examples, or the deterministic A–G expectations.

## Final verdict

**PASS.**

- Build: SUCCESS.
- Official examples: 6/6 (3 binary exact-byte + 3 oracle self-check).
- Deterministic A–G + formatting + zero-denominator: 8/8 (+1 edge) PASS.
- Randomized differential: 4100/4100 PASS (seeds 1234567, 42, 99999, 271828).

The binary's output is byte-exact (one line, single trailing `\n`, correct
3-decimal formatting) and matches the spec on every tested case, including the
hard guards (example3 / case F dirty-writeback L2-MRU accounting, case G LRU
ordering, inclusion-driven L1 invalidation, and both write-allocate policies).

## Artifacts (all under tests/validator/)

- `oracle.py` — independent spec-derived oracle.
- `run_validation.py` — main runner (examples + A–G + formatting + 300/N random).
- `extra_seeds.py` — supplementary multi-seed differential stress.
- `traces/` — A–G trace files plus `empty.trace`, `H_zerodenom.trace`.
- `_summary.json`, `_run_log.txt`, `_extra_seeds.txt` — machine/human run logs.
