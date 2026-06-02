# HW1 Branch Predictor — Implementation Notes

> Local documentation only. **Do not include this file (or `tests/`, `.claude/`,
> build artifacts) in the submission archive.** The submission contains exactly
> one file: `bp.c`.

## 1. Files changed / created

| File | Status | Purpose |
|------|--------|---------|
| `bp.c` | **Implemented** (was a stub) | The predictor — the only submission file. |
| `bp_api.h` | untouched | Authoritative API (given). |
| `bp_main.c` | untouched | Provided driver (given). |
| `makefile` | untouched | Build (auto-detects `bp.c` vs `bp.cpp`). |
| `input_examples/*` | untouched | Provided sample traces + expected outputs. |
| `IMPLEMENTATION_NOTES.md` | created | This document (local only). |
| `.claude/agents/branch-predictor-validator.md` | created | Black-box validator subagent (local only). |
| `tests/oracle.py` | created | Independent spec-derived reference oracle (local only). |
| `tests/validate.py` | created | Black-box test driver (local only). |

`bp.c` was chosen over `bp.cpp` because the project already ships a `bp.c`
skeleton and the makefile keys off it; the implementation is portable C99 with
no nonstandard dependencies, so it builds cleanly on the course VM (`gcc -std=c99`).

## 2. Data structures

A single static `Predictor P` holds all state (see `bp.c`):

- **Config:** `btbSize, historySize, tagSize, fsmState, isGlobalHist,
  isGlobalTable, share`.
- **Derived:** `indexBits = log2(btbSize)`, `indexMask = btbSize-1`,
  `tagMask`, `historyMask = (1<<historySize)-1`, `tableEntries = 2^historySize`.
- **BTB:** `BtbEntry btb[btbSize]`, each entry =
  `{ bool valid; uint32_t tag; uint32_t target; uint32_t localHistory;
  unsigned *localTable; }`. `localTable` is allocated only in local-table mode.
- **Global:** `uint32_t globalHistory`, `unsigned *globalTable`
  (allocated only in global-table mode).
- **Stats:** `branchCount`, `flushCount`.

All counters are stored as `unsigned` (values 0..3).

## 3. BTB index / tag formulas

Addresses are 32-bit, word-aligned; the BTB index starts at bit 2.

```
indexBits   = log2(btbSize)
btbIndex    = (pc >> 2) & (btbSize - 1)
tagStartBit = 2 + indexBits
tag         = (tagSize == 0) ? 0
                             : (pc >> (2 + indexBits)) & ((1u << tagSize) - 1)
```

- `btbSize == 1` ⇒ `indexBits == 0`, index always 0, tag starts at bit 2.
- `tagSize == 0` ⇒ tag is 0 for every PC (any valid entry at the index is a tag hit).

## 4. FSM / history / share behavior

**FSM** — 2-bit saturating bimodal counter: `0=SNT,1=WNT,2=WT,3=ST`.
Predict taken iff `counter >= 2`. On update: taken ⇒ `min(c+1,3)`, not-taken ⇒
`max(c-1,0)`. Every counter is initialized to `fsmState`.

**History** — `historySize` bits. The *current* history is used to index the
FSM table; *after* the FSM is updated, the outcome is shifted in:
`history = ((history << 1) | (taken?1:0)) & ((1<<historySize)-1)`.
- Global history: one register, init 0, never reset on replacement.
- Local history: one register per entry, init 0, reset to 0 on insertion/replacement.

**FSM tables** — each table has `2^historySize` 2-bit entries.
- Global table: one, init once to `fsmState`, never reset on replacement.
- Local tables: one per entry, init to `fsmState`, reinitialized on insertion/replacement.

**Share (GShare/LShare)** — applies **only** with a global FSM table. The base
history is the global history (if `isGlobalHist`) or the entry's local history
(otherwise). Then:
```
not_using_share : fsmIndex = history
using_share_lsb : fsmIndex = history ^ ((pc >> 2)  & ((1<<historySize)-1))
using_share_mid : fsmIndex = history ^ ((pc >> 16) & ((1<<historySize)-1))
```
With local tables, `share` is ignored and `fsmIndex = history`. The share bit
slice always takes `historySize` PC bits regardless of `tagSize`.

## 5. Flush-counting rule

In `BP_update`:
```
actualNextPc = taken ? targetPc : (pc + 4)
flush if pred_dst != actualNextPc
```
This single comparison captures every flush cause: wrong direction (NT↔T),
wrong target on a taken prediction, and cold-miss-then-taken. `br_num` equals
the number of `BP_update` calls.

## 6. Theoretical memory-size formula (bits)

```
baseBTB     = btbSize * (1 + tagSize + 30)        // valid + tag + 30-bit target
historyBits = isGlobalHist  ? historySize         : btbSize * historySize
tableBits   = isGlobalTable ? 2 * 2^historySize   : btbSize * 2 * 2^historySize
size        = baseBTB + historyBits + tableBits
```
The target is counted as 30 bits (word-aligned). The size is the configuration
size, independent of how many entries are currently valid. Verified against the
three provided examples (134, 124, 634).

## 7. Replacement vs. partial-tag aliasing

`BP_update` computes `hit = valid && (storedTag == computedTag)`.
- **Hit:** keep `valid`/`tag`/local state; only refresh the stored `target`.
- **Miss / replacement** (invalid, or same index + different tag): set valid,
  store new tag and target, **reset local history** (local-hist mode) and
  **reinitialize the local table** (local-table mode). Global history/table are
  never touched.
- **Partial-tag aliasing:** two different full PCs with the same index *and* the
  same partial tag are treated as the same branch — no replacement, no reset.
  They intentionally interfere through the shared entry. With `tagSize == 0`
  this means all PCs at a given index alias.

EXE-stage ordering on a miss: local components are reset *first*, then the FSM
counter and history are updated with the current outcome. Hence after inserting
into a fresh entry, the relevant counter becomes `min(fsmState+1,3)` (taken) or
`max(fsmState-1,0)` (not taken).

## 8. Build and run

The local machine has no native `gcc`/`make`; a portable C/C++ compiler is
available through the `ziglang` pip package (`python -m ziglang cc`), which is
what was used here. On the course VM, just use `make`.

**Course VM (canonical):**
```
make
./bp_main input_examples/example1.trc
```

**Local (zig cc, equivalent to the makefile's C path `gcc -std=c99 -Wall`):**
```
python -m ziglang cc -std=c99 -Wall -c bp.c       -o bp.o
python -m ziglang cc -std=c99 -Wall -c bp_main.c  -o bp_main.o
python -m ziglang cc -o bp_main.exe bp_main.o bp.o
./bp_main.exe input_examples/example1.trc
```

## 9. Validation performed

- **Provided examples:** `example1/2/3` — executable output matches the expected
  `.out` files **exactly** (predictions + `flush_num`/`br_num`/`size`).
- **Independent oracle:** `tests/oracle.py` (derived only from the spec, never
  from `bp.c`) independently reproduces all three `.out` files exactly.
- **Black-box cross-check** (`tests/validate.py`, one process per test through
  the executable):
  - **36 deterministic** targeted cases — cold misses (NT/T), all 4 init FSM
    states, saturation, every `btbSize` (1,2,4,8,16,32), `historySize` 1 and 8,
    `tagSize` 0 and per-size maxima, all 4 history/table combinations, all 3
    share modes (with global + local history), share-ignored-with-local-tables,
    same-index/different-tag replacement (local-hist and local-table resets),
    global-state-not-reset, target-change flush, direction flushes.
  - **1500 randomized** cases over legal random configs/traces (seed 20260601),
    using small PC pools to force frequent collisions and replacements.
  - **Result: 1536/1536 PASS** — every prediction (taken + dst) and the final
    stats match the oracle.

Re-run: `python tests\validate.py` (set `BP_NRAND` to change the random count).
```
Deterministic: 36/36 passed
Randomized:    1500/1500 passed (seed=20260601)
VERDICT: PASS
```

## 10. Assumptions

- `bp.c` (C99) chosen because the project ships a `bp.c` skeleton and the
  makefile selects it. Pure portable C — no external libraries.
- The `int Shared` API parameter encodes `0=not_using_share`, `1=using_share_lsb`,
  `2=using_share_mid`, matching how `bp_main.c` parses the config line.
- Target PCs are stored as full 32-bit values for behavior but counted as 30
  bits in the size formula, per spec.
- `BP_GetStats` is called once at the end, so it frees all dynamic allocations.
- `BP_init` is defensive about re-initialization (frees prior state), which also
  makes API-level multi-case harnesses safe.
```
