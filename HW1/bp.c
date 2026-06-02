/* 046267 Computer Architecture - HW #1                                 */
/* This file holds the implementation of the 2-level branch predictor   */
/* simulator. It implements the API declared in bp_api.h.               */
/*                                                                       */
/* Design overview:                                                      */
/*  - Direct-mapped BTB indexed by PC bits starting at bit 2.            */
/*  - Per-branch 2-bit saturating bimodal FSM counters.                  */
/*  - History register(s): one global, or one per BTB entry (local).    */
/*  - FSM table(s): one global, or one per BTB entry (local).            */
/*  - Optional GShare/LShare indexing (only when the table is global).   */
/* All formulas follow the assignment specification exactly.            */

#include "bp_api.h"
#include <stdlib.h>

/* Share-mode encodings, matching how bp_main.c parses the config line. */
#define SHARE_NONE 0
#define SHARE_LSB  1
#define SHARE_MID  2

/* One direct-mapped BTB entry. Local history/table are only meaningful  */
/* (and only allocated) in the corresponding local modes.               */
typedef struct {
    bool      valid;        /* entry holds a known branch                */
    uint32_t  tag;          /* partial tag extracted from the PC         */
    uint32_t  target;       /* stored branch target PC                   */
    uint32_t  localHistory; /* per-entry history register (local hist)   */
    unsigned *localTable;   /* per-entry FSM table (local tables)        */
} BtbEntry;

/* Single global predictor state. Allocated in BP_init, freed in GetStats.*/
typedef struct {
    /* Configuration */
    unsigned btbSize;
    unsigned historySize;
    unsigned tagSize;
    unsigned fsmState;      /* initial value of every FSM counter        */
    bool     isGlobalHist;
    bool     isGlobalTable;
    int      share;         /* SHARE_NONE / SHARE_LSB / SHARE_MID         */

    /* Derived values */
    unsigned indexBits;     /* log2(btbSize)                              */
    uint32_t indexMask;     /* btbSize - 1                                */
    uint32_t tagMask;       /* (1<<tagSize)-1, or 0 when tagSize==0       */
    uint32_t historyMask;   /* (1<<historySize)-1                         */
    unsigned tableEntries;  /* 2^historySize                              */

    /* State */
    BtbEntry *btb;
    uint32_t  globalHistory;
    unsigned *globalTable;  /* only used when isGlobalTable               */

    /* Statistics */
    unsigned branchCount;
    unsigned flushCount;
} Predictor;

static Predictor P;

/* log2 of a power-of-two value in {1,2,4,8,16,32}. */
static unsigned log2PowerOfTwo(unsigned x) {
    unsigned n = 0;
    while (x > 1) { x >>= 1; ++n; }
    return n;
}

/* Direct-mapped index: PC bits [2 .. 2+indexBits-1]. */
static uint32_t getIndex(uint32_t pc) {
    return (pc >> 2) & P.indexMask;
}

/* Partial tag: tagSize PC bits starting right above the index bits. */
static uint32_t getTag(uint32_t pc) {
    if (P.tagSize == 0) {
        return 0; /* spec: tagSize 0 => tag is 0 for all PCs */
    }
    return (pc >> (2 + P.indexBits)) & P.tagMask;
}

/* historySize PC bits used for share XOR. Bit 2 for LSB, bit 16 for MID. */
static uint32_t getShareBits(uint32_t pc) {
    if (P.share == SHARE_LSB) {
        return (pc >> 2) & P.historyMask;
    }
    if (P.share == SHARE_MID) {
        return (pc >> 16) & P.historyMask;
    }
    return 0;
}

/* FSM index = history, XORed with share bits only when the table is */
/* global AND a share mode is active. Result always has historySize bits. */
static uint32_t getFsmIndex(uint32_t pc, uint32_t history) {
    if (P.isGlobalTable && P.share != SHARE_NONE) {
        return (history ^ getShareBits(pc)) & P.historyMask;
    }
    return history & P.historyMask;
}

/* 2-bit saturating counter update. */
static unsigned updateCounter(unsigned c, bool taken) {
    if (taken) {
        return (c < 3) ? c + 1 : 3;
    }
    return (c > 0) ? c - 1 : 0;
}

/* Shift the actual outcome into a history register. */
static uint32_t updateHistory(uint32_t h, bool taken) {
    return ((h << 1) | (taken ? 1u : 0u)) & P.historyMask;
}

int BP_init(unsigned btbSize, unsigned historySize, unsigned tagSize, unsigned fsmState,
            bool isGlobalHist, bool isGlobalTable, int Shared) {
    unsigned i, j;

    /* Reset any previous state (defensive: supports re-init). */
    if (P.btb != NULL) {
        for (i = 0; i < P.btbSize; ++i) {
            free(P.btb[i].localTable);
        }
        free(P.btb);
        P.btb = NULL;
    }
    free(P.globalTable);
    P.globalTable = NULL;

    P.btbSize       = btbSize;
    P.historySize   = historySize;
    P.tagSize       = tagSize;
    P.fsmState      = fsmState;
    P.isGlobalHist  = isGlobalHist;
    P.isGlobalTable = isGlobalTable;
    P.share         = Shared;

    P.indexBits    = log2PowerOfTwo(btbSize);
    P.indexMask    = btbSize - 1;
    P.tagMask      = (tagSize == 0) ? 0u : ((1u << tagSize) - 1u);
    P.historyMask  = (1u << historySize) - 1u;
    P.tableEntries = (1u << historySize);

    P.globalHistory = 0;
    P.branchCount   = 0;
    P.flushCount    = 0;

    /* Allocate the BTB; every entry starts invalid. */
    P.btb = (BtbEntry *) calloc(btbSize, sizeof(BtbEntry));
    if (P.btb == NULL) {
        return -1;
    }
    for (i = 0; i < btbSize; ++i) {
        P.btb[i].valid        = false;
        P.btb[i].tag          = 0;
        P.btb[i].target       = 0;
        P.btb[i].localHistory = 0;
        P.btb[i].localTable   = NULL;

        if (!isGlobalTable) {
            P.btb[i].localTable =
                (unsigned *) malloc(P.tableEntries * sizeof(unsigned));
            if (P.btb[i].localTable == NULL) {
                return -1;
            }
            for (j = 0; j < P.tableEntries; ++j) {
                P.btb[i].localTable[j] = fsmState;
            }
        }
    }

    /* Allocate the single global FSM table when in global-table mode. */
    if (isGlobalTable) {
        P.globalTable = (unsigned *) malloc(P.tableEntries * sizeof(unsigned));
        if (P.globalTable == NULL) {
            return -1;
        }
        for (j = 0; j < P.tableEntries; ++j) {
            P.globalTable[j] = fsmState;
        }
    }

    return 0;
}

bool BP_predict(uint32_t pc, uint32_t *dst) {
    uint32_t index = getIndex(pc);
    uint32_t tag   = getTag(pc);
    BtbEntry *e    = &P.btb[index];
    uint32_t history, fsmIndex;
    unsigned counter;

    /* Unknown branch: invalid entry or tag mismatch => default not-taken. */
    if (!e->valid || e->tag != tag) {
        *dst = pc + 4;
        return false;
    }

    history  = P.isGlobalHist ? P.globalHistory : e->localHistory;
    fsmIndex = getFsmIndex(pc, history);
    counter  = P.isGlobalTable ? P.globalTable[fsmIndex]
                               : e->localTable[fsmIndex];

    if (counter >= 2) {            /* WT / ST => taken */
        *dst = e->target;
        return true;
    }
    *dst = pc + 4;                 /* SNT / WNT => not taken */
    return false;
}

void BP_update(uint32_t pc, uint32_t targetPc, bool taken, uint32_t pred_dst) {
    uint32_t index = getIndex(pc);
    uint32_t tag   = getTag(pc);
    BtbEntry *e    = &P.btb[index];
    uint32_t actualNextPc, history, fsmIndex;
    bool hit;
    unsigned j;

    /* Stats: one branch per update; flush when the speculative next PC */
    /* differs from the real next PC (wrong direction or wrong target).  */
    P.branchCount++;
    actualNextPc = taken ? targetPc : (pc + 4);
    if (pred_dst != actualNextPc) {
        P.flushCount++;
    }

    hit = e->valid && (e->tag == tag);

    if (!hit) {
        /* New branch in this entry: insert and reset local components. */
        e->valid  = true;
        e->tag    = tag;
        e->target = targetPc;
        if (!P.isGlobalHist) {
            e->localHistory = 0;
        }
        if (!P.isGlobalTable) {
            for (j = 0; j < P.tableEntries; ++j) {
                e->localTable[j] = P.fsmState;
            }
        }
    } else {
        /* Existing branch: refresh the stored target, keep local state. */
        e->target = targetPc;
    }

    /* Read the current history (after any insertion reset), then update */
    /* the relevant FSM counter, then shift the outcome into history.    */
    history  = P.isGlobalHist ? P.globalHistory : e->localHistory;
    fsmIndex = getFsmIndex(pc, history);

    if (P.isGlobalTable) {
        P.globalTable[fsmIndex] = updateCounter(P.globalTable[fsmIndex], taken);
    } else {
        e->localTable[fsmIndex] = updateCounter(e->localTable[fsmIndex], taken);
    }

    if (P.isGlobalHist) {
        P.globalHistory = updateHistory(P.globalHistory, taken);
    } else {
        e->localHistory = updateHistory(e->localHistory, taken);
    }
}

void BP_GetStats(SIM_stats *curStats) {
    unsigned i;
    unsigned long baseBTB, historyBits, tableBits;

    /* Theoretical configuration size (bits), per the assignment formula. */
    baseBTB     = (unsigned long) P.btbSize * (1 + P.tagSize + 30);
    historyBits = P.isGlobalHist ? P.historySize
                                 : (unsigned long) P.btbSize * P.historySize;
    tableBits   = P.isGlobalTable ? (unsigned long) 2 * P.tableEntries
                                  : (unsigned long) P.btbSize * 2 * P.tableEntries;

    curStats->br_num    = P.branchCount;
    curStats->flush_num = P.flushCount;
    curStats->size      = (unsigned) (baseBTB + historyBits + tableBits);

    /* This is called once at the end; release all dynamic allocations. */
    if (P.btb != NULL) {
        for (i = 0; i < P.btbSize; ++i) {
            free(P.btb[i].localTable);
        }
        free(P.btb);
        P.btb = NULL;
    }
    free(P.globalTable);
    P.globalTable = NULL;
}
