"""
Independent reference oracle for the Technion 046267 HW1 branch predictor.

This oracle is derived solely from the assignment specification (NOT from
bp.c). It is used by validate.py to check the compiled implementation as a
black box.
"""

SHARE_NONE, SHARE_LSB, SHARE_MID = 0, 1, 2


def log2(x):
    n = 0
    while x > 1:
        x >>= 1
        n += 1
    return n


class Oracle:
    def __init__(self, btbSize, historySize, tagSize, fsmState,
                 isGlobalHist, isGlobalTable, share):
        self.btbSize = btbSize
        self.historySize = historySize
        self.tagSize = tagSize
        self.fsmState = fsmState
        self.isGlobalHist = isGlobalHist
        self.isGlobalTable = isGlobalTable
        self.share = share if isGlobalTable else SHARE_NONE  # share only w/ global table

        self.indexBits = log2(btbSize)
        self.indexMask = btbSize - 1
        self.tagMask = 0 if tagSize == 0 else ((1 << tagSize) - 1)
        self.historyMask = (1 << historySize) - 1
        self.tableEntries = 1 << historySize

        # BTB entries
        self.valid = [False] * btbSize
        self.tag = [0] * btbSize
        self.target = [0] * btbSize
        self.localHist = [0] * btbSize
        if not isGlobalTable:
            self.localTable = [[fsmState] * self.tableEntries for _ in range(btbSize)]
        else:
            self.localTable = None

        self.globalHist = 0
        self.globalTable = [fsmState] * self.tableEntries if isGlobalTable else None

        self.branchCount = 0
        self.flushCount = 0

    # --- bit helpers ---
    def _index(self, pc):
        return (pc >> 2) & self.indexMask

    def _tag(self, pc):
        if self.tagSize == 0:
            return 0
        return (pc >> (2 + self.indexBits)) & self.tagMask

    def _shareBits(self, pc):
        if self.share == SHARE_LSB:
            return (pc >> 2) & self.historyMask
        if self.share == SHARE_MID:
            return (pc >> 16) & self.historyMask
        return 0

    def _fsmIndex(self, pc, history):
        if self.isGlobalTable and self.share != SHARE_NONE:
            return (history ^ self._shareBits(pc)) & self.historyMask
        return history & self.historyMask

    # --- API ---
    def predict(self, pc):
        """Return (taken_bool, dst_uint32)."""
        idx = self._index(pc)
        tag = self._tag(pc)
        if (not self.valid[idx]) or self.tag[idx] != tag:
            return (False, (pc + 4) & 0xFFFFFFFF)
        history = self.globalHist if self.isGlobalHist else self.localHist[idx]
        fi = self._fsmIndex(pc, history)
        counter = self.globalTable[fi] if self.isGlobalTable else self.localTable[idx][fi]
        if counter >= 2:
            return (True, self.target[idx])
        return (False, (pc + 4) & 0xFFFFFFFF)

    def update(self, pc, targetPc, taken, pred_dst):
        self.branchCount += 1
        actualNext = targetPc if taken else ((pc + 4) & 0xFFFFFFFF)
        if pred_dst != actualNext:
            self.flushCount += 1

        idx = self._index(pc)
        tag = self._tag(pc)
        hit = self.valid[idx] and self.tag[idx] == tag

        if not hit:
            self.valid[idx] = True
            self.tag[idx] = tag
            self.target[idx] = targetPc
            if not self.isGlobalHist:
                self.localHist[idx] = 0
            if not self.isGlobalTable:
                self.localTable[idx] = [self.fsmState] * self.tableEntries
        else:
            self.target[idx] = targetPc

        history = self.globalHist if self.isGlobalHist else self.localHist[idx]
        fi = self._fsmIndex(pc, history)

        if self.isGlobalTable:
            self.globalTable[fi] = self._upd(self.globalTable[fi], taken)
        else:
            self.localTable[idx][fi] = self._upd(self.localTable[idx][fi], taken)

        newHist = ((history << 1) | (1 if taken else 0)) & self.historyMask
        if self.isGlobalHist:
            self.globalHist = newHist
        else:
            self.localHist[idx] = newHist

    @staticmethod
    def _upd(c, taken):
        if taken:
            return c + 1 if c < 3 else 3
        return c - 1 if c > 0 else 0

    def stats(self):
        baseBTB = self.btbSize * (1 + self.tagSize + 30)
        historyBits = self.historySize if self.isGlobalHist else self.btbSize * self.historySize
        if self.isGlobalTable:
            tableBits = 2 * self.tableEntries
        else:
            tableBits = self.btbSize * 2 * self.tableEntries
        return (self.flushCount, self.branchCount, baseBTB + historyBits + tableBits)
