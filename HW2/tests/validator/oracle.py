#!/usr/bin/env python3
"""
Independent oracle for the HW2 two-level cache simulator.

Derived SOLELY from .claude/HW2_CACHE_SPEC.md (no implementation source was read).

Model summary (spec sections referenced in comments):
  - Two levels L1, L2, both data caches, both write-back (sec 3).
  - Inclusive hierarchy (sec 3, 8).
  - True LRU per set; empty at start; fill and hit both make MRU (sec 3).
  - L1 accessed every trace access; L2 demand-accessed once per L1 miss (sec 5, 6).
  - Timing: L1 hit = l1; L1 miss/L2 hit = l1+l2; L1 miss/L2 miss = l1+l2+mem (sec 4).
  - Background writebacks add no cycles, are not demand accesses / misses (sec 4,7,8).
  - Dirty L1->L2 writeback marks L2 line dirty AND makes it MRU in L2 (sec 7, CRITICAL).
  - L2 eviction invalidates the block in L1 (inclusion) regardless of dirty (sec 8).
  - wr-alloc 0/1 behavior per sec 6.2 / 6.3.
  - Ordering for an L1-miss/L2-miss demand fill: fill L2 first, then L1 (sec 8).

Output (sec 5):
  L1miss=<r1> L2miss=<r2> AccTimeAvg=<t>\n
  each with exactly 3 decimals, rounded to nearest.
  L2miss denominator 0 => 0.000.
"""
import sys


class CacheLevel:
    """One cache level: array of sets, each set is a list of way-entries.

    A way-entry is a dict {tag, blockAddr, dirty} or None if invalid.
    LRU order is maintained by position in the per-set list:
      index 0 = LRU (oldest), index -1 = MRU (newest).
    """

    def __init__(self, log_size, log_bsize, log_assoc):
        self.bsize = log_bsize
        self.ways = 1 << log_assoc
        size_bytes = 1 << log_size
        block_bytes = 1 << log_bsize
        # numSets = sizeBytes / (blockBytes * ways) = 1 << (size - bsize - assoc)
        self.num_sets = size_bytes // (block_bytes * self.ways)
        if self.num_sets < 1:
            self.num_sets = 1
        self.set_mask = self.num_sets - 1
        # each set: list of present block addresses, LRU at front, MRU at back
        # store dict per entry to track dirty
        self.sets = [[] for _ in range(self.num_sets)]

    def set_index(self, block_addr):
        return block_addr & self.set_mask

    def find(self, block_addr):
        """Return the entry dict if present, else None. Does NOT update LRU."""
        s = self.sets[self.set_index(block_addr)]
        for e in s:
            if e['block'] == block_addr:
                return e
        return None

    def make_mru(self, block_addr):
        """Move an existing block to MRU position."""
        s = self.sets[self.set_index(block_addr)]
        for i, e in enumerate(s):
            if e['block'] == block_addr:
                s.append(s.pop(i))
                return e
        return None

    def fill(self, block_addr, dirty):
        """Fill a new block as MRU. Returns evicted entry dict or None.

        Caller guarantees block is not already present.
        """
        s = self.sets[self.set_index(block_addr)]
        evicted = None
        if len(s) >= self.ways:
            evicted = s.pop(0)  # evict LRU (front)
        s.append({'block': block_addr, 'dirty': dirty})
        return evicted

    def invalidate(self, block_addr):
        """Remove a block if present (inclusion). Returns the removed entry or None."""
        s = self.sets[self.set_index(block_addr)]
        for i, e in enumerate(s):
            if e['block'] == block_addr:
                return s.pop(i)
        return None


class Simulator:
    def __init__(self, mem_cyc, bsize, wr_alloc,
                 l1_size, l1_assoc, l1_cyc,
                 l2_size, l2_assoc, l2_cyc):
        self.mem_cyc = mem_cyc
        self.bsize = bsize
        self.wr_alloc = wr_alloc
        self.l1_cyc = l1_cyc
        self.l2_cyc = l2_cyc
        self.l1 = CacheLevel(l1_size, bsize, l1_assoc)
        self.l2 = CacheLevel(l2_size, bsize, l2_assoc)

        self.total = 0
        self.l1_misses = 0
        self.l2_demand = 0
        self.l2_misses = 0
        self.total_cycles = 0

    # -- helpers for the two background effects --------------------------------

    def _l1_fill(self, block_addr, dirty):
        """Fill block into L1 as clean/dirty; handle dirty-victim writeback to L2
        (sec 7): mark L2 line dirty and make it MRU; no cycles/counters."""
        evicted = self.l1.fill(block_addr, dirty)
        if evicted is not None and evicted['dirty']:
            # background writeback to L2: refresh (MRU) + mark dirty
            l2e = self.l2.make_mru(evicted['block'])
            if l2e is not None:  # by inclusion it should exist
                l2e['dirty'] = True
            # if not present, drop silently (sec 7)

    def _l2_fill(self, block_addr, dirty):
        """Fill block into L2; handle inclusion: evicted L2 block invalidated in
        L1 (sec 8). No cycles/counters."""
        evicted = self.l2.fill(block_addr, dirty)
        if evicted is not None:
            # inclusion: invalidate in L1 if present (dirty or clean -> discard)
            self.l1.invalidate(evicted['block'])

    # -- main access -----------------------------------------------------------

    def access(self, op, address):
        self.total += 1
        block = address >> self.bsize

        l1e = self.l1.find(block)
        if l1e is not None:
            # L1 hit
            self.l1.make_mru(block)
            if op == 'w':
                l1e['dirty'] = True
            self.total_cycles += self.l1_cyc
            return

        # L1 miss
        self.l1_misses += 1
        self.l2_demand += 1
        l2e = self.l2.find(block)

        if op == 'r':
            if l2e is not None:
                # L2 hit: make MRU, fill L1 clean
                self.l2.make_mru(block)
                self._l1_fill(block, dirty=False)
                self.total_cycles += self.l1_cyc + self.l2_cyc
            else:
                # L2 miss: fill L2 clean (with inclusion eviction), then L1 clean
                self.l2_misses += 1
                self._l2_fill(block, dirty=False)
                self._l1_fill(block, dirty=False)
                self.total_cycles += self.l1_cyc + self.l2_cyc + self.mem_cyc
            return

        # op == 'w'
        if self.wr_alloc == 1:
            # Write Allocate
            if l2e is not None:
                # L2 hit: make MRU, fill L1 dirty
                self.l2.make_mru(block)
                self._l1_fill(block, dirty=True)
                self.total_cycles += self.l1_cyc + self.l2_cyc
            else:
                # L2 miss: fill L2 clean (+inclusion), then L1 dirty
                self.l2_misses += 1
                self._l2_fill(block, dirty=False)
                self._l1_fill(block, dirty=True)
                self.total_cycles += self.l1_cyc + self.l2_cyc + self.mem_cyc
        else:
            # No Write Allocate: do not allocate into L1 in any sub-case
            if l2e is not None:
                # L2 hit: mark L2 dirty, make MRU
                self.l2.make_mru(block)
                l2e['dirty'] = True
                self.total_cycles += self.l1_cyc + self.l2_cyc
            else:
                # L2 miss: write to memory, allocate nothing
                self.l2_misses += 1
                self.total_cycles += self.l1_cyc + self.l2_cyc + self.mem_cyc

    def result_line(self):
        l1_rate = (self.l1_misses / self.total) if self.total else 0.0
        l2_rate = (self.l2_misses / self.l2_demand) if self.l2_demand else 0.0
        acc = (self.total_cycles / self.total) if self.total else 0.0
        return "L1miss={:.3f} L2miss={:.3f} AccTimeAvg={:.3f}".format(
            l1_rate, l2_rate, acc)


def parse_args(argv):
    """argv = [tracefile, --flag, value, ...]. Returns (tracefile, cfg dict)."""
    tracefile = argv[0]
    flags = {}
    i = 1
    while i < len(argv):
        key = argv[i]
        val = int(argv[i + 1])
        flags[key] = val
        i += 2
    cfg = dict(
        mem_cyc=flags['--mem-cyc'],
        bsize=flags['--bsize'],
        wr_alloc=flags['--wr-alloc'],
        l1_size=flags['--l1-size'],
        l1_assoc=flags['--l1-assoc'],
        l1_cyc=flags['--l1-cyc'],
        l2_size=flags['--l2-size'],
        l2_assoc=flags['--l2-assoc'],
        l2_cyc=flags['--l2-cyc'],
    )
    return tracefile, cfg


def run_trace(tracefile, cfg):
    sim = Simulator(**cfg)
    with open(tracefile, 'r') as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            parts = line.split()
            op = parts[0]
            addr = int(parts[1], 16)
            sim.access(op, addr)
    return sim.result_line()


def main():
    tracefile, cfg = parse_args(sys.argv[1:])
    print(run_trace(tracefile, cfg))


if __name__ == '__main__':
    main()
