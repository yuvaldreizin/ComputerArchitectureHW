/*
 * cacheSim.cpp - Technion Computer Architecture HW2
 *
 * Two-level (L1 + L2) inclusive, write-back data-cache simulator with LRU
 * replacement, configurable Write-Allocate / No-Write-Allocate policy.
 *
 * The program reads a memory-access trace and prints exactly one line:
 *
 *     L1miss=<rate> L2miss=<rate> AccTimeAvg=<avg>\n
 *
 * with each value formatted to 3 decimal places.
 *
 * Core ideas:
 *  - Address decomposition: every access uses blockAddr = address >> bsize.
 *    For a cache with N sets:  setIndex = blockAddr & (N-1),  tag = blockAddr >> setBits.
 *    Each line stores the FULL block address so an L2 eviction can locate and
 *    invalidate the corresponding L1 line (inclusion), independent of geometry.
 *  - LRU: a single monotonically increasing counter ("clock") timestamps every
 *    touch (fill / hit / write-back). The victim of a full set is the valid line
 *    with the smallest timestamp. Distinct timestamps => deterministic, exact LRU.
 *  - Inclusion: any block in L1 is also in L2. When L2 evicts a block, the L1
 *    copy (if any) is invalidated.
 *  - Background traffic (L1->L2 dirty write-back, L2->memory write-back,
 *    inclusion invalidations) never adds cycles and never affects miss counters.
 *    A dirty L1->L2 write-back DOES refresh (make MRU) the touched L2 line.
 */

#include <cstdio>
#include <cstdlib>
#include <cstdint>
#include <string>
#include <vector>
#include <fstream>
#include <sstream>
#include <iostream>

using std::string;
using std::ifstream;
using std::stringstream;
using std::vector;
using std::cerr;
using std::endl;

/* A single cache line / way. */
struct CacheLine {
	bool valid;
	bool dirty;
	uint64_t blockAddr; // full block address (address >> bsize); identifies the block
	uint64_t lru;       // timestamp of last touch; larger == more recently used
	CacheLine() : valid(false), dirty(false), blockAddr(0), lru(0) {}
};

/*
 * A set-associative cache. Geometry is derived from log2 parameters.
 * Lines are stored in a flat vector laid out set-major: way w of set s is
 * lines[s * ways + w].
 */
class Cache {
public:
	unsigned numSets;
	unsigned ways;
	unsigned setBits;
	vector<CacheLine> lines;

	Cache(unsigned sizeLog, unsigned assocLog, unsigned blockLog) {
		ways = 1u << assocLog;
		// number of blocks = capacity / blockBytes = 2^(sizeLog-blockLog)
		unsigned numBlocks = 1u << (sizeLog - blockLog);
		numSets = numBlocks / ways;                 // = 2^(sizeLog-blockLog-assocLog)
		if (numSets == 0) numSets = 1;              // defensive; valid inputs give >=1
		setBits = sizeLog - blockLog - assocLog;
		lines.assign((size_t) numSets * ways, CacheLine());
	}

	// numSets is a power of two, so & (numSets-1) == % numSets.
	unsigned setIndexOf(uint64_t blockAddr) const {
		return (unsigned) (blockAddr & (uint64_t) (numSets - 1));
	}

	CacheLine &at(unsigned setIdx, unsigned way) {
		return lines[(size_t) setIdx * ways + way];
	}

	// Return the way holding blockAddr in its set, or -1 if absent (miss).
	int findWay(uint64_t blockAddr) {
		unsigned s = setIndexOf(blockAddr);
		for (unsigned w = 0; w < ways; ++w) {
			CacheLine &ln = at(s, w);
			if (ln.valid && ln.blockAddr == blockAddr) return (int) w;
		}
		return -1;
	}
};

/*
 * The two-level simulator: owns L1, L2, configuration, the LRU clock and all
 * counters, and implements the per-access state machine.
 */
class CacheSimulator {
public:
	Cache l1;
	Cache l2;
	unsigned bsize;
	unsigned l1Cyc, l2Cyc, memCyc;
	unsigned wrAlloc; // 1 = Write Allocate, 0 = No Write Allocate

	uint64_t clock_;
	uint64_t total;       // total trace accesses
	uint64_t l1Misses;    // accesses that miss in L1
	uint64_t l2Demand;    // demand L2 accesses (one per L1 miss)
	uint64_t l2Misses;    // demand L2 accesses that miss
	uint64_t totalCycles; // sum of per-access times

	CacheSimulator(unsigned memCyc_, unsigned bsize_, unsigned wrAlloc_,
	               unsigned l1Size, unsigned l1Assoc, unsigned l1Cyc_,
	               unsigned l2Size, unsigned l2Assoc, unsigned l2Cyc_)
		: l1(l1Size, l1Assoc, bsize_),
		  l2(l2Size, l2Assoc, bsize_),
		  bsize(bsize_),
		  l1Cyc(l1Cyc_), l2Cyc(l2Cyc_), memCyc(memCyc_),
		  wrAlloc(wrAlloc_),
		  clock_(0), total(0), l1Misses(0), l2Demand(0), l2Misses(0),
		  totalCycles(0) {}

	uint64_t tick() { return ++clock_; }

	// Mark a present line as most-recently-used.
	void touch(Cache &c, uint64_t blockAddr) {
		int w = c.findWay(blockAddr);
		if (w >= 0) c.at(c.setIndexOf(blockAddr), (unsigned) w).lru = tick();
	}

	/*
	 * Fill blockAddr into cache c with the given dirty state (block assumed
	 * absent). Uses a free way if available, otherwise evicts the LRU valid
	 * line. Returns true and fills evBlock/evDirty when a valid line was
	 * evicted; the new line becomes MRU.
	 */
	bool fill(Cache &c, uint64_t blockAddr, bool dirty,
	          uint64_t &evBlock, bool &evDirty) {
		unsigned s = c.setIndexOf(blockAddr);
		int chosen = -1;
		uint64_t minLru = UINT64_MAX;
		unsigned lruWay = 0;
		for (unsigned w = 0; w < c.ways; ++w) {
			CacheLine &ln = c.at(s, w);
			if (!ln.valid) { chosen = (int) w; break; }   // prefer a free way
			if (ln.lru < minLru) { minLru = ln.lru; lruWay = w; }
		}
		bool evicted = false;
		if (chosen < 0) {                                  // set full -> evict LRU
			CacheLine &v = c.at(s, lruWay);
			evBlock = v.blockAddr;
			evDirty = v.dirty;
			evicted = true;
			chosen = (int) lruWay;
		}
		CacheLine &ln = c.at(s, (unsigned) chosen);
		ln.valid = true;
		ln.dirty = dirty;
		ln.blockAddr = blockAddr;
		ln.lru = tick();
		return evicted;
	}

	// Remove blockAddr from cache c if present (used for inclusion in L1).
	void invalidate(Cache &c, uint64_t blockAddr) {
		int w = c.findWay(blockAddr);
		if (w >= 0) c.at(c.setIndexOf(blockAddr), (unsigned) w).valid = false;
	}

	/*
	 * Background write-back of a dirty L1 victim into L2: mark the L2 line
	 * dirty and refresh its LRU (make it MRU). No cycles, no counter changes.
	 * By inclusion the L2 line should exist; if not, silently drop.
	 */
	void writebackToL2(uint64_t blockAddr) {
		int w = l2.findWay(blockAddr);
		if (w >= 0) {
			CacheLine &ln = l2.at(l2.setIndexOf(blockAddr), (unsigned) w);
			ln.dirty = true;
			ln.lru = tick();
		}
	}

	// Fill into L1; if a dirty line is evicted, write it back to L2.
	void fillL1(uint64_t b, bool dirty) {
		uint64_t evB = 0;
		bool evD = false;
		if (fill(l1, b, dirty, evB, evD) && evD) writebackToL2(evB);
	}

	// Fill into L2 (clean); if a line is evicted, invalidate it in L1 (inclusion).
	void fillL2(uint64_t b) {
		uint64_t evB = 0;
		bool evD = false;
		if (fill(l2, b, false, evB, evD)) invalidate(l1, evB);
		(void) evD; // dirty L2 victim => background memory write-back, no effect
	}

	/* Process one trace access. */
	void access(char op, uint64_t addr) {
		bool isWrite = (op == 'w' || op == 'W');
		total++;
		uint64_t b = addr >> bsize;

		int w1 = l1.findWay(b);
		if (w1 >= 0) {                                   // ---- L1 hit ----
			CacheLine &ln = l1.at(l1.setIndexOf(b), (unsigned) w1);
			ln.lru = tick();
			if (isWrite) ln.dirty = true;
			totalCycles += l1Cyc;
			return;
		}

		// ---- L1 miss: one demand access to L2 ----
		l1Misses++;
		l2Demand++;

		int w2 = l2.findWay(b);
		if (w2 >= 0) {                                   // ---- L2 hit ----
			CacheLine &l2ln = l2.at(l2.setIndexOf(b), (unsigned) w2);
			l2ln.lru = tick();
			if (!isWrite) {
				fillL1(b, false);                        // read fills L1 clean
			} else if (wrAlloc == 1) {
				fillL1(b, true);                         // write-allocate: L1 dirty
				// L2 copy stays clean/stale; future L1 write-back updates it.
			} else {
				l2ln.dirty = true;                       // no-write-allocate: write at L2
			}
			totalCycles += l1Cyc + l2Cyc;
		} else {                                         // ---- L2 miss ----
			l2Misses++;
			if (isWrite && wrAlloc == 0) {
				// No-write-allocate write miss: write to memory, allocate nothing.
			} else {
				fillL2(b);                               // bring block into L2 (clean)
				fillL1(b, isWrite);                      // and into L1 (dirty iff write)
			}
			totalCycles += l1Cyc + l2Cyc + memCyc;
		}
	}

	double l1MissRate() const {
		return total ? (double) l1Misses / (double) total : 0.0;
	}
	double l2MissRate() const {
		return l2Demand ? (double) l2Misses / (double) l2Demand : 0.0;
	}
	double avgAccessTime() const {
		return total ? (double) totalCycles / (double) total : 0.0;
	}
};

int main(int argc, char **argv) {
	// A valid invocation is: ./cacheSim <trace> + 9 "--flag value" pairs = 20 tokens
	// (argv[0]..argv[19]). The parse loop below reads through argv[19], so require
	// argc >= 20; otherwise argv[19] is the NULL terminator and atoi(NULL) is UB.
	if (argc < 20) {
		cerr << "Not enough arguments" << endl;
		return 0;
	}

	// First argument is the trace file path.
	char *fileString = argv[1];
	ifstream file(fileString);
	if (!file || !file.good()) {
		cerr << "File not found" << endl;
		return 0;
	}

	unsigned MemCyc = 0, BSize = 0, L1Size = 0, L2Size = 0, L1Assoc = 0,
	         L2Assoc = 0, L1Cyc = 0, L2Cyc = 0, WrAlloc = 0;

	// Parse flags by name (accepts the canonical order and any reordering).
	for (int i = 2; i < 19; i += 2) {
		string s(argv[i]);
		if (s == "--mem-cyc") {
			MemCyc = (unsigned) atoi(argv[i + 1]);
		} else if (s == "--bsize") {
			BSize = (unsigned) atoi(argv[i + 1]);
		} else if (s == "--l1-size") {
			L1Size = (unsigned) atoi(argv[i + 1]);
		} else if (s == "--l2-size") {
			L2Size = (unsigned) atoi(argv[i + 1]);
		} else if (s == "--l1-cyc") {
			L1Cyc = (unsigned) atoi(argv[i + 1]);
		} else if (s == "--l2-cyc") {
			L2Cyc = (unsigned) atoi(argv[i + 1]);
		} else if (s == "--l1-assoc") {
			L1Assoc = (unsigned) atoi(argv[i + 1]);
		} else if (s == "--l2-assoc") {
			L2Assoc = (unsigned) atoi(argv[i + 1]);
		} else if (s == "--wr-alloc") {
			WrAlloc = (unsigned) atoi(argv[i + 1]);
		} else {
			cerr << "Error in arguments" << endl;
			return 0;
		}
	}

	CacheSimulator sim(MemCyc, BSize, WrAlloc,
	                   L1Size, L1Assoc, L1Cyc,
	                   L2Size, L2Assoc, L2Cyc);

	string line;
	while (getline(file, line)) {
		stringstream ss(line);
		char operation = 0;
		string address;
		if (!(ss >> operation >> address)) {
			continue; // skip blank / malformed lines (e.g. trailing newline)
		}
		// strtoull with base 16 accepts an optional "0x"/"0X" prefix.
		uint64_t addr = (uint64_t) strtoull(address.c_str(), NULL, 16);
		sim.access(operation, addr);
	}

	double L1MissRate = sim.l1MissRate();
	double L2MissRate = sim.l2MissRate();
	double avgAccTime = sim.avgAccessTime();

	printf("L1miss=%.03f ", L1MissRate);
	printf("L2miss=%.03f ", L2MissRate);
	printf("AccTimeAvg=%.03f\n", avgAccTime);

	return 0;
}
