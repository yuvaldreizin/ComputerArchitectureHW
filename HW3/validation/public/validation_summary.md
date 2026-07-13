# HW3 validation summary (2026-07-13 11:36, final adjudicated)

Overall (gating categories): **PASS**
Manifest hash: `6d4c87c166bd6670fe8d8021c03815b80341ebb18bdefb6aff96a533af94c25a` (verified intact before and after every run phase, including a final post-run check)

## Final full-suite results (frozen tests, phased sequential execution)

| category | gating | passed | failed |
|---|---|---|---|
| official | yes | 2 | 0 |
| deterministic | yes | 30 | 0 |
| api_harness | yes | 37 | 0 |
| random_small | yes | 2200 | 0 |
| random_large | yes | 104 | 0 |
| stress | yes | 6 | 0 |
| community_secondary | no | 256 | 0 |

Additional (non-frozen orchestration, same frozen tests/oracle):

| check | result |
|---|---|
| adjudication re-runs of 6 disputed large cases (3 configs x 5 reps) | 90/90 PASS, all bit-identical to oracle |
| UBSan sweep (officials + 30 det + 200 small + 15 large + API harness) | PASS (0 diagnostics) |
| API harness vs RELEASE object (re-confirmation) | 37/37 |
| ASan | SKIPPED (zig Windows runtime link failure: __asan_handle_no_return) |
| Valgrind | SKIPPED (no Linux/WSL) |

## Recorded history: first full run (2026-07-13 09:36-09:42) FAILED

The first monolithic run reported random_large 98/104 (large_073, 075,
077, 079, 080, 081; large_077 with exit=1). ADJUDICATION: environmental
host interference, not an implementation defect. The monolithic runner
rewrote one shared lat.dat/trace.in pair per test inside the
OneDrive-synced tree; during one contiguous window the product exe
transiently read stale/partial input. Evidence: all 6 failures cluster in
large_073..081 (the largest files in that window, 44k-200k lines) while
interleaved 5k-20k cases passed and all other 2298 randomized cases
passed; exit=1 on large_077 is an input-read failure signature; 90/90
adjudication re-runs pass (including 30 runs under the ORIGINAL shared
OneDrive tmp conditions) with bit-identical stdout (sha256) equal to the
oracle; the full phased re-run of every frozen category has 0 failures;
UBSan is clean on the six exact disputed inputs. No expected value was
changed; no test was removed or weakened; the frozen manifest verified
intact throughout.

- WARN/stress: timing ok: t25k=0.30s t100k=0.31s ratio=1.0
- WARN/community_secondary: community expected outputs agree with oracle on all 256 sampled cases
