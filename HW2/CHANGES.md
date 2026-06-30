# HW2 Cache Simulator — Changes & Validation Log

Technion Computer Architecture HW2: a two-level (L1+L2), inclusive, write-back,
LRU data-cache simulator with a configurable Write-Allocate / No-Write-Allocate
policy. Implemented from the assignment specification and the provided example
files only (no third-party or online solutions).

---

## Files changed / created

### `cacheSim.cpp` — rewritten (was a skeleton)
The provided file was only an argument-parsing skeleton with debug prints to
stdout and uninitialized result variables. It now contains the full simulator.

What changed and why:
- **Removed all per-access debug output** (the skeleton printed
  `operation: ... address ...` to stdout). The assignment requires that nothing
  be printed per access and that stdout contain exactly one result line.
- **Kept the required interface**: same executable name (`cacheSim`), same
  first-arg-is-trace-file convention, and the same name-based flag parsing loop
  (`for i = 2; i < 19; i += 2`) so the exact assignment argument order is
  accepted (and any reordering by name also works).
- **Argument-count guard fixed to `argc < 20`** (was `< 19`). A valid invocation
  is `./cacheSim <trace>` + 9 `--flag value` pairs = 20 tokens (`argv[0..19]`),
  and the parse loop reads through `argv[19]`. With the old `< 19` check a
  malformed 19-token command slipped past and the loop read `argv[19]`, which is
  the `NULL` terminator, making `atoi(NULL)` undefined behavior. `< 20` rejects
  that cleanly (stderr only) and accepts every valid command (extras such as a
  trailing `--vic-cache 0` give `argc >= 22`, still fine).
- **Added the cache model** with clean structures:
  - `CacheLine { valid, dirty, blockAddr, lru }` — stores the **full block
    address** so an L2 eviction can locate and invalidate the matching L1 line
    regardless of differing geometry (inclusion).
  - `Cache { numSets, ways, setBits, lines[] }` — geometry derived from the
    log2 parameters; flat set-major storage; `setIndex = blockAddr & (numSets-1)`.
  - `CacheSimulator { l1, l2, params, clock, counters }` — owns the LRU clock
    and all counters and implements the per-access state machine.
- **LRU**: a single monotonically increasing `clock` timestamps every touch
  (fill / hit / write-back). The victim of a full set is the valid line with the
  smallest timestamp. Because every touch gets a unique increasing value, LRU is
  deterministic and exact (no ties).
- **Address decomposition**: `blockAddr = address >> bsize`; addresses parsed
  with `strtoull(.., 16)` into 64-bit-safe integers (accepts the `0x` prefix).
  All shifts that depend on log2 inputs avoid `1 << n` overflow by construction
  (inputs are small) and use unsigned types.
- **Accounting** (integer counters, converted to `double` only for output):
  - L1 accessed once per trace access; `L1miss = l1Misses / totalAccesses`.
  - L2 accessed once per **demand** L1 miss; `L2miss = l2Misses / l2DemandAccesses`.
  - Background L1→L2 write-backs and L2→memory write-backs and inclusion
    invalidations add **no cycles** and change **no** miss counters.
  - `AccTimeAvg = totalCycles / totalAccesses`, where each access costs
    `l1_cyc` (L1 hit), `l1_cyc + l2_cyc` (L2 hit), or
    `l1_cyc + l2_cyc + mem_cyc` (L2 miss).
  - Division-by-zero guarded (empty trace / zero L2 demand → `0.000`).
- **Output**: exactly `printf("L1miss=%.03f L2miss=%.03f AccTimeAvg=%.03f\n", ...)`
  semantics — three decimals, single spaces, one trailing newline, nothing else
  on stdout; errors go to stderr only.

### `makefile` — updated
- Builds an executable named exactly **`cacheSim`**.
- Uses `g++ -std=c++11 -Wall -Wextra -O2` (warnings enabled, no external libs).
- Provides a `.PHONY: clean` target removing `*.o` and `cacheSim`.
- `make clean && make` works on a standard GNU/Linux toolchain (course VM).

### `CHANGES.md` — created (this file).

### `.claude/HW2_CACHE_SPEC.md` — created
A complete **behavioral** specification for black-box validation: invocation,
argument meanings, derived geometry, trace format, the cache model, timing,
statistics, the exact output format, the full per-access state machine for read /
write-allocate / no-write-allocate, the L1 and L2 eviction + inclusion rules, and
a table of worked reference cases (the official examples and hand cases A–G). It
contains **no** implementation details from `cacheSim.cpp` (no code, no class
names) so a blind validator can derive expected outputs from it alone.

### `.claude/agents/cache-validator.md` — created
A project-level Claude Code sub-agent: a **blind** validator that builds expected
results only from `.claude/HW2_CACHE_SPEC.md` + examples, never inspecting
implementation source. It builds, runs the binary, writes an independent oracle,
and compares exact stdout. (Includes a note that on this dev machine `make`/`g++`
are absent, so it falls back to the bundled zig clang toolchain for local builds;
on the course VM the canonical build is `make`.)

### `tests/validator/` — created (by the blind validation run)
- `oracle.py` — independent, spec-derived reference simulator.
- `run_validation.py`, `extra_seeds.py` — the validation runners.
- `traces/` — deterministic test traces A–G plus `empty.trace`,
  `H_zerodenom.trace`.
- `validation_report.md` — the validation report (see below).
- `_summary.json`, `_run_log.txt`, `_extra_*.txt` — run logs.

---

## Behavioral interpretation pinned by the official examples

The assignment text left a few behaviors implicit; the provided examples
disambiguate them. The most important one:

- **A dirty L1→L2 write-back refreshes (makes MRU) the touched L2 line.**
  Official `example3` only yields `L2miss=0.833` if the write-back of a dirty L1
  victim updates that block's LRU position in L2, so it survives a later L2
  eviction and produces a final L2 hit. Without this rule the same trace gives
  `L2miss=1.000`. This is implemented and documented in the spec (§7) and the
  oracle. The write-back still does **not** count as an L2 demand access or miss
  and adds no cycles.
- On an access that misses both L1 and L2 (read or write-allocate), the demand
  block is filled into **L2 first** (which may evict an L2 line and invalidate
  the corresponding L1 line for inclusion), then into **L1** (which may evict a
  dirty L1 line and write it back to L2).

All other behaviors follow the assignment's stated per-access state machine.

---

## Assumptions

- Inputs are valid power-of-two configurations (`size - bsize - assoc >= 0` per
  level, giving `numSets >= 1`); code is defensive but does not validate this.
- Each trace access is 4 bytes and 4-byte aligned (low two bits `00`), as stated.
- Blank/whitespace-only lines in a trace are ignored.
- Addresses may carry a `0x`/`0X` prefix; parsed as unsigned hex (64-bit safe).
- The single `--wr-alloc` flag applies to both L1 and L2.
- "Cache size" is data capacity only (tag/metadata excluded).
- Output uses round-to-nearest at 3 decimals (standard `printf` rounding); all
  official examples and hand cases round cleanly.

---

## Build

Canonical (course VM, GNU/Linux):
```
make clean && make        # produces ./cacheSim
```

This development machine has no `g++`/`make`/WSL; the binary was built and
exercised locally with the bundled zig clang toolchain as a stand-in compiler
(the makefile itself is unchanged and targets `g++`):
```
python -m ziglang c++ -std=c++11 -Wall -Wextra -o cacheSim cacheSim.cpp
```
The source compiles with **0 warnings** under `-Wall -Wextra` (clang/C++11).

---

## Validation

Run the official examples and the full blind suite:
```
# Official examples (from examples/):
./cacheSim example1_trace --mem-cyc 100 --bsize 3 --wr-alloc 1 --l1-size 4 --l1-assoc 1 --l1-cyc 1 --l2-size 6 --l2-assoc 0 --l2-cyc 5
./cacheSim example2_trace --mem-cyc 50  --bsize 4 --wr-alloc 1 --l1-size 6 --l1-assoc 1 --l1-cyc 2 --l2-size 8 --l2-assoc 2 --l2-cyc 4
./cacheSim example3_trace --mem-cyc 10  --bsize 2 --wr-alloc 1 --l1-size 4 --l1-assoc 1 --l1-cyc 1 --l2-size 4 --l2-assoc 2 --l2-cyc 5

# Blind validator suite (writes tests/validator/validation_report.md):
python tests/validator/run_validation.py
python tests/validator/extra_seeds.py
```

### Results

| Category | Result |
|----------|--------|
| Build (`-Wall -Wextra`) | SUCCESS, 0 warnings |
| Official examples 1–3 (exact bytes, CR-stripped, single `\n`) | 3/3 PASS |
| Independent oracle reproduces official examples from spec | 3/3 PASS |
| Deterministic hand cases A–G + formatting + zero-denominator | 8/8 (+1 edge) PASS |
| Randomized differential (binary vs spec-derived oracle), both `--wr-alloc` modes | 4100/4100 PASS (seeds 1234567, 42, 99999, 271828) |

**Final status: PASS.** Full details in
[`tests/validator/validation_report.md`](tests/validator/validation_report.md).

### Additional validation — bundled `CompArchTests.zip` suites + white-box review

After the blind black-box pass, the implementation was also checked against the
course test bundle (`../CompArchTests.zip`, see the repo `README.md`) and given a
white-box code audit. The official assignment PDF (bundled in the zip) was read
and **confirms the behavioral interpretation** used here (data-only, L1/L2,
write-back, WA/NWA, inclusive, LRU, the timing formulas, and explicitly that an
"L1→L2 access caused by a write-back does not affect L2's miss-rate").

Bundled HW2 reference suites — each test runs the binary and compares the result
line to the suite's expected output:

| Suite | Result |
|-------|--------|
| Official `examples/` (3) | 3/3 PASS |
| `segel-tests/` (course staff, this year, 20) | 20/20 PASS |
| `FINAL_tests/test2/` (course staff, last year, 20) | 20/20 PASS |
| `FINAL_tests/examples/` (3) | 3/3 PASS |
| `tests/` (community full-command, 40) | 40/40 PASS |
| `new_tests/tests/` (community, 40) | 40/40 PASS |
| `cacheyCheckers` in-scope `--vic-cache 0` subset (477) | 477/477 PASS |
| **In-scope total** | **603/603 PASS, 0 failures** |

The 479 skipped `cacheyCheckers` cases use `--vic-cache 1`, a *victim-cache*
extension from a different/extended assignment variant (not part of this HW2);
they are correctly out of scope. Our parser harmlessly ignores a trailing
`--vic-cache 0` and produces the standard result.

White-box correctness review (an agent that *did* read `cacheSim.cpp`, auditing
LRU, inclusion, write-back accounting, both write-allocate policies, counters,
geometry/overflow, arg/IO parsing, rounding, and UB): **no correctness bugs
found**; categories verified by reasoning plus 6000 randomized differential cases
vs an independent oracle and the in-scope reference suite. (The official examples
are all `--wr-alloc 1`; the review specifically exercised the `--wr-alloc 0` paths
with dedicated traces.)

---

## Notes on output bytes (Windows vs Linux)

On Windows the locally built binary's stdout ends with `\r\n` (the C runtime's
text-mode `\n`→`\r\n` translation). On the Linux course VM (where grading occurs)
`printf("\n")` emits a single `0x0A`. After CR-stripping, the local output is a
byte-exact match to the official outputs (one line, single trailing `\n`). No
code change is needed or made for this; the source is correct on Linux.

---

## Submission reminder

The official submission must include the **source** (`cacheSim.cpp`) and the
**`makefile`**, and the built executable must be named exactly **`cacheSim`**
(produced by `make`). The `.claude/` and `tests/` directories are supporting
material (spec, validator, tests) and are not required by the grader.

### Packaged submission

`hw2_209233204_318829249.tar.gz` was created per the assignment's submission
instructions: a gzip-compressed tar named `hw2_<ID1>_<ID2>.tar.gz` containing
exactly the two required files at the archive root (flat layout, matching the
course's example submissions):

```
./cacheSim.cpp
./makefile
```

Built with `tar -czf hw2_209233204_318829249.tar.gz ./cacheSim.cpp ./makefile`.
Verified: gzip integrity OK; extracts to the two files; compiles cleanly from the
extracted source and reproduces the example outputs. Both files use LF line
endings and the makefile recipes are TAB-indented, so `make` works on the Linux
course VM.
