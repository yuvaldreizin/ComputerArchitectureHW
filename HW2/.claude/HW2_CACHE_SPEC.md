# HW2 Cache Simulator — Behavioral Specification (`cacheSim`)

This file is the **single source of truth for black-box validation**. It describes
*what the program must do and output*, derived from the assignment text and the
official example input/output pairs. It deliberately contains **no implementation
details** (no class names, no source code, no internal data structures). A blind
validator must be able to write an independent oracle from this file alone and
predict the exact stdout of `cacheSim` for any trace + configuration.

---

## 1. Invocation

```
./cacheSim <input file> --mem-cyc <#cyc> --bsize <log2(block bytes)> \
  --wr-alloc <0|1> --l1-size <log2(bytes)> --l1-assoc <log2(#ways)> --l1-cyc <#cyc> \
  --l2-size <log2(bytes)> --l2-assoc <log2(#ways)> --l2-cyc <#cyc>
```

* The first positional argument is the trace file path.
* All `--flag value` arguments are integers. The canonical order is exactly the
  one above; the program must at least accept that order.
* All sizes/associativities are given as **base-2 logarithms**.

### Argument meanings

| Flag         | Meaning                                                                 |
|--------------|-------------------------------------------------------------------------|
| `--mem-cyc`  | Main-memory access time, in cycles (not necessarily a power of two).     |
| `--bsize`    | log2(block size in bytes). Same block size for L1 and L2.                |
| `--wr-alloc` | `0` = No Write Allocate, `1` = Write Allocate (one flag for both caches).|
| `--l1-size`  | log2(L1 **data** capacity in bytes).                                     |
| `--l1-assoc` | log2(number of L1 ways).                                                 |
| `--l1-cyc`   | L1 access time, in cycles.                                               |
| `--l2-size`  | log2(L2 **data** capacity in bytes).                                     |
| `--l2-assoc` | log2(number of L2 ways).                                                 |
| `--l2-cyc`   | L2 access time, in cycles.                                               |

"Capacity" is **data only** — tag/metadata overhead is not counted.

### Derived geometry (per cache)

```
blockBytes = 1 << bsize
ways       = 1 << assoc
sizeBytes  = 1 << size
numSets    = sizeBytes / (blockBytes * ways)      # = 1 << (size - bsize - assoc)
setBits    = log2(numSets) = size - bsize - assoc
```

Inputs are guaranteed to be valid powers-of-two configurations.

---

## 2. Trace file format

* One memory access per line: `<op> <hex-address>`, whitespace-separated.
* `op` is `r` (read) or `w` (write).
* Address is hexadecimal, e.g. `0x1ff91ca8`. Parse as a 32-bit (use 64-bit-safe
  parsing) unsigned value.
* Every access is 4 bytes; every address is 4-byte aligned (low 2 bits `00`).
* Ignore empty/trailing blank lines.
* The simulator prints **nothing per access**.

### Address decomposition

```
blockAddr = address >> bsize                       # block (line) address
setIndex  = blockAddr % numSets  ==  blockAddr & (numSets - 1)
tag       = blockAddr >> setBits
```

A cache line is uniquely identified by its full `blockAddr`. (`blockAddr` is the
same value for L1 and L2 because `bsize` is shared; only `setIndex`/`tag` differ
between the two levels.)

---

## 3. Cache model

* Two levels, **L1** and **L2**, both **data caches**.
* Both caches are **write-back**.
* Both caches use the single `--wr-alloc` policy (Write Allocate or No Write
  Allocate).
* The hierarchy is **inclusive**: every block present in L1 must also be present
  in L2.
* Replacement policy is **true LRU**, per set:
  * Both caches start **empty**.
  * Filling a new line makes it **most-recently-used (MRU)**.
  * A hit makes the accessed line **MRU**.
  * When a set has a free (invalid) way, use it; otherwise evict the
    **least-recently-used (LRU)** valid line.
  * LRU ordering must be deterministic and exact.

---

## 4. Timing

Access time charged per trace access (levels do **not** include lower levels):

| Outcome                  | Cycles charged                |
|--------------------------|-------------------------------|
| L1 hit                   | `l1_cyc`                      |
| L1 miss, L2 hit          | `l1_cyc + l2_cyc`             |
| L1 miss, L2 miss         | `l1_cyc + l2_cyc + mem_cyc`   |

* **No** extra time is added for write-backs or memory write-backs.
* Dirty vs. clean eviction does **not** change access time.

---

## 5. Statistics & output

Let:

* `totalAccesses`  = number of trace accesses.
* `l1Misses`       = number of accesses that miss in L1.
* `l2DemandAccesses` = number of times L2 is accessed **on demand** (i.e. once
  per L1 miss). Background L1→L2 write-backs are **not** demand accesses.
* `l2Misses`       = number of demand L2 accesses that miss in L2.
* `totalCycles`    = sum of access times over all accesses.

```
L1MissRate = l1Misses / totalAccesses
L2MissRate = l2Misses / l2DemandAccesses     # if denominator 0, output 0.000
AccTimeAvg = totalCycles / totalAccesses
```

### Output line (exact)

Print exactly **one** line to stdout, then a single trailing newline:

```
L1miss=<r1> L2miss=<r2> AccTimeAvg=<t>
```

Formatting:

* Each value is decimal (not percent), **exactly 3 digits after the decimal
  point**, rounded to nearest.
* Single spaces between the three fields; field names exactly `L1miss`,
  `L2miss`, `AccTimeAvg`.
* No other characters on stdout; errors (if any) go to stderr only.
* Example: `L1miss=0.123 L2miss=0.456 AccTimeAvg=7.890\n`

---

## 6. Per-access behavior (authoritative)

L1 is accessed on **every** trace access. L2 is accessed (a "demand access")
**only on an L1 miss**. The block address `b = address >> bsize` is used for both
levels.

### 6.1 Read (`r`)

1. **L1 hit** → make L1 line MRU. Charge `l1_cyc`.
2. **L1 miss** → count one L1 miss; perform one L2 demand access:
   * **L2 hit** → make L2 line MRU. Fill the block into L1 as **clean**
     (handling any L1 eviction, §7). Charge `l1_cyc + l2_cyc`.
   * **L2 miss** → count one L2 miss. Fill the block into L2 as **clean**
     (handling any L2 eviction + inclusion, §8), then fill it into L1 as
     **clean** (handling any L1 eviction, §7). Charge `l1_cyc + l2_cyc + mem_cyc`.

### 6.2 Write with Write Allocate (`--wr-alloc 1`)

1. **L1 hit** → mark the L1 line **dirty**, make it MRU. Charge `l1_cyc`.
2. **L1 miss** → count one L1 miss; one L2 demand access:
   * **L2 hit** → make L2 line MRU. Fill the block into L1 and mark it **dirty**
     (the L2 copy may stay clean/stale; a later L1 eviction writes it back).
     Handle any L1 eviction (§7). Charge `l1_cyc + l2_cyc`.
   * **L2 miss** → count one L2 miss. Fill the block into L2 as **clean**
     (handle L2 eviction + inclusion, §8), then fill it into L1 as **dirty**
     (handle L1 eviction, §7). Charge `l1_cyc + l2_cyc + mem_cyc`.

### 6.3 Write with No Write Allocate (`--wr-alloc 0`)

1. **L1 hit** → mark the L1 line **dirty**, make it MRU. Charge `l1_cyc`.
2. **L1 miss** → count one L1 miss; one L2 demand access. **Do not allocate into
   L1** in any sub-case.
   * **L2 hit** → mark the L2 line **dirty** (write is applied at L2), make it
     MRU. Charge `l1_cyc + l2_cyc`.
   * **L2 miss** → count one L2 miss. Write goes to memory; **allocate nothing**
     (neither L1 nor L2). Charge `l1_cyc + l2_cyc + mem_cyc`.

---

## 7. L1 eviction / fill rule

When filling a block into an L1 set:

* If a way is free, use it. Otherwise evict the **LRU** valid L1 line.
* If the evicted L1 line is **clean**, discard it (no effect).
* If the evicted L1 line is **dirty**, it is **written back to L2** as a
  *background* effect:
  * The corresponding L2 line is marked **dirty**.
  * **CRITICAL:** the write-back **touches** that L2 line — it becomes
    **most-recently-used (MRU)** in its L2 set. (This is observable: it changes
    which L2 line is later chosen as the LRU victim.)
  * It does **not** count as an L2 demand access, does **not** count as an L2
    miss, and adds **no** cycles.
  * By inclusion the target L2 line exists; if it somehow does not, drop the
    write-back silently (no effect).
* The freshly filled L1 line becomes MRU.

> **Why this rule matters (validator note):** Official `example3` only yields
> `L2miss=0.833` if a dirty write-back of an L1 victim refreshes that block's LRU
> position in L2, so the block survives a later L2 eviction and produces a final
> L2 hit. If the write-back did **not** touch L2 LRU, the same trace gives
> `L2miss=1.000`. Treat "write-back makes the L2 line MRU" as a hard requirement.

---

## 8. L2 eviction / inclusion rule

When filling a block into an L2 set:

* If a way is free, use it. Otherwise evict the **LRU** valid L2 line.
* Evicting a dirty L2 line implies a background memory write-back: adds **no**
  cycles and changes **no** miss counters.
* **Inclusion:** whether the evicted L2 line was dirty or clean, if that block is
  currently present in L1, it must be **invalidated in L1** (removed) to preserve
  inclusion. If the invalidated L1 line was dirty, the data is discarded in the
  background — **no** timing or counter impact (the block is leaving the
  hierarchy).
* The freshly filled L2 line becomes MRU.

### Operation ordering within one L1-miss/L2-miss access (read or write-allocate)

1. Fill the demand block into **L2** first (this may evict an L2 victim and, by
   §8, invalidate that victim in L1).
2. Then fill the demand block into **L1** (this may evict an L1 victim and, by
   §7, write it back to L2 — refreshing that L2 line's LRU).

---

## 9. Worked reference cases (must match exactly)

Small timing (`--mem-cyc 10 --l1-cyc 1 --l2-cyc 2`) unless noted.

| # | Trace | Config tail (after `--mem-cyc 10 --bsize 2 --wr-alloc`) | Expected |
|---|-------|--------------------------------------------------------|----------|
| A | `r 0x0` | `1 --l1-size 2 --l1-assoc 0 --l1-cyc 1 --l2-size 3 --l2-assoc 0 --l2-cyc 2` | `L1miss=1.000 L2miss=1.000 AccTimeAvg=13.000` |
| B | `r 0x0`×3 | same as A | `L1miss=0.333 L2miss=1.000 AccTimeAvg=5.000` |
| C | `r 0x0; r 0x4; r 0x0` | same as A | `L1miss=1.000 L2miss=0.667 AccTimeAvg=9.667` |
| D | `w 0x0; r 0x0` | same as A (`--wr-alloc 1`) | `L1miss=0.500 L2miss=1.000 AccTimeAvg=7.000` |
| E | `w 0x0; r 0x0` | `0 --l1-size 2 --l1-assoc 0 --l1-cyc 1 --l2-size 3 --l2-assoc 0 --l2-cyc 2` | `L1miss=1.000 L2miss=1.000 AccTimeAvg=13.000` |
| F | `w 0x0; w 0x4` | same as A (`--wr-alloc 1`) | `L1miss=1.000 L2miss=1.000 AccTimeAvg=13.000` |
| G | `r 0x0; r 0x8; r 0x0; r 0x10; r 0x8` | `1 --l1-size 3 --l1-assoc 1 --l1-cyc 1 --l2-size 5 --l2-assoc 2 --l2-cyc 2` | `L1miss=0.800 L2miss=0.750 AccTimeAvg=8.600` |

Case F is the L1-write-back accounting guard: both writes miss L1 and L2; the
second L1 fill evicts dirty block 0 and writes it back to L2, but that write-back
must **not** inflate the L2 demand denominator (else `L2miss` wrongly becomes
`0.667`).

Case G is the LRU-ordering guard: the `r 0x0` at step 3 makes block 0 MRU, so the
later L1 fill evicts block `0x8` (block 2), not block 0.

### Official examples (in `examples/`)

| File set | Command tail | Expected output |
|----------|--------------|-----------------|
| example1 | `--mem-cyc 100 --bsize 3 --wr-alloc 1 --l1-size 4 --l1-assoc 1 --l1-cyc 1 --l2-size 6 --l2-assoc 0 --l2-cyc 5` | `L1miss=0.857 L2miss=0.917 AccTimeAvg=83.857` |
| example2 | `--mem-cyc 50 --bsize 4 --wr-alloc 1 --l1-size 6 --l1-assoc 1 --l1-cyc 2 --l2-size 8 --l2-assoc 2 --l2-cyc 4` | `L1miss=1.000 L2miss=0.500 AccTimeAvg=31.000` |
| example3 | `--mem-cyc 10 --bsize 2 --wr-alloc 1 --l1-size 4 --l1-assoc 1 --l1-cyc 1 --l2-size 4 --l2-assoc 2 --l2-cyc 5` | `L1miss=1.000 L2miss=0.833 AccTimeAvg=14.333` |
