/* 046267 Computer Architecture - HW #3 */
/* Implementation for the dataflow statistics calculator */

#include "dflow_calc.h"

/* Number of architectural registers in the analyzed target machine */
#define NUM_REGS 32

/* Analysis results for one program trace.
   Owned exclusively by this module: allocated in analyzeProg(), released in
   freeProgCtx(). The opaque ProgCtx handle returned to the caller is a
   pointer to this structure, so any number of independent contexts may be
   alive at once (no global state is used).
   All per-instruction results are precomputed once so that every query is
   answered in O(1) with no graph traversal. */
typedef struct {
    unsigned int numOfInsts; /* trace length */
    int *src1Dep;            /* per inst: producer index of src1, -1 = Entry */
    int *src2Dep;            /* per inst: producer index of src2, -1 = Entry */
    int *depth;              /* per inst: longest latency-weighted path from
                                Entry to the START of the instruction (its own
                                latency excluded) */
    int progDepth;           /* longest Entry->Exit path in clock cycles */
} ProgAnalysis;

ProgCtx analyzeProg(const unsigned int opsLatency[], const InstInfo progTrace[], unsigned int numOfInsts) {
    /* latestWriter[r] = index of the most recent instruction (so far) whose
       destination is register r, or -1 while r has only its Entry value.
       This is exactly the RAW producer table: since only true register
       dependencies are modeled, the producer of a source operand is the
       latest earlier writer of that register. */
    int latestWriter[NUM_REGS];
    ProgAnalysis *ctx;
    unsigned int i;
    int r;

    /* A nonempty trace requires both input arrays (defensive; the supplied
       driver never passes NULL) */
    if (numOfInsts > 0 && (opsLatency == NULL || progTrace == NULL))
        return PROG_CTX_NULL;

    ctx = (ProgAnalysis *)malloc(sizeof(ProgAnalysis));
    if (ctx == NULL)
        return PROG_CTX_NULL;
    ctx->numOfInsts = numOfInsts;
    ctx->src1Dep = NULL;
    ctx->src2Dep = NULL;
    ctx->depth = NULL;
    ctx->progDepth = 0;

    /* Empty trace: a valid, queryable context whose program depth is 0 and
       for which every instruction index is invalid. */
    if (numOfInsts == 0)
        return ctx;

    ctx->src1Dep = (int *)malloc((size_t)numOfInsts * sizeof(int));
    ctx->src2Dep = (int *)malloc((size_t)numOfInsts * sizeof(int));
    ctx->depth   = (int *)malloc((size_t)numOfInsts * sizeof(int));
    if (ctx->src1Dep == NULL || ctx->src2Dep == NULL || ctx->depth == NULL) {
        /* Partial allocation: release whatever was obtained (free(NULL) is
           a no-op, so freeProgCtx handles every partial combination). */
        freeProgCtx(ctx);
        return PROG_CTX_NULL;
    }

    for (r = 0; r < NUM_REGS; ++r)
        latestWriter[r] = -1;

    /* One pass in trace (commit) order.
       Depth recurrence: completion(p) = depth(p) + latency(opcode(p));
       depth(i) = max over i's producers of completion(producer), 0 for Entry.
       Program depth = max over all i of completion(i): the Exit node depends
       (with zero own latency) on every otherwise-unconsumed instruction, so
       the maximum over terminals equals the maximum over all instructions. */
    /* Latency of instruction idx; an opcode outside the opsLatency table
       (non-conforming input) contributes 0 rather than reading out of
       bounds. */
    #define INST_LATENCY(idx) \
        ((progTrace[idx].opcode < MAX_OPS) ? (int)opsLatency[progTrace[idx].opcode] : 0)

    for (i = 0; i < numOfInsts; ++i) {
        const InstInfo *inst = &progTrace[i];
        int dep1, dep2, ready1, ready2, completion;

        /* Resolve BOTH source producers from the table as it stood BEFORE
           this instruction: an instruction reads its operands before writing
           its destination, so when dstIdx equals src1Idx and/or src2Idx the
           dependency is on the previous writer, never on the instruction
           itself. Sources outside 0..31 (non-conforming input) have no
           writer and fall back to Entry. */
        dep1 = (inst->src1Idx < NUM_REGS) ? latestWriter[inst->src1Idx] : -1;
        dep2 = (inst->src2Idx < NUM_REGS) ? latestWriter[inst->src2Idx] : -1;
        ctx->src1Dep[i] = dep1;
        ctx->src2Dep[i] = dep2;

        /* An operand is ready when its producer completes; Entry data is
           ready at cycle 0. The instruction can start only when both
           operands are ready. */
        ready1 = (dep1 == -1) ? 0 : ctx->depth[dep1] + INST_LATENCY(dep1);
        ready2 = (dep2 == -1) ? 0 : ctx->depth[dep2] + INST_LATENCY(dep2);
        ctx->depth[i] = (ready1 > ready2) ? ready1 : ready2;

        completion = ctx->depth[i] + INST_LATENCY(i);
        if (completion > ctx->progDepth)
            ctx->progDepth = completion;

        /* Only now does this instruction become the latest writer of its
           destination (later consumers depend on it, it does not depend on
           itself). dstIdx is signed per the header; a destination outside
           0..31 (non-conforming input) is ignored rather than corrupting
           memory. */
        if (inst->dstIdx >= 0 && inst->dstIdx < NUM_REGS)
            latestWriter[inst->dstIdx] = (int)i;
    }
    #undef INST_LATENCY

    return ctx;
}

void freeProgCtx(ProgCtx ctx) {
    ProgAnalysis *pa = (ProgAnalysis *)ctx;
    if (pa == NULL)
        return; /* tolerate NULL like free() */
    /* Each array pointer is either a live allocation or NULL (set on
       creation), so this also cleans up after a partial analyzeProg(). */
    free(pa->src1Dep);
    free(pa->src2Dep);
    free(pa->depth);
    free(pa);
}

int getInstDepth(ProgCtx ctx, unsigned int theInst) {
    const ProgAnalysis *pa = (const ProgAnalysis *)ctx;
    if (pa == NULL || theInst >= pa->numOfInsts)
        return -1; /* invalid context or instruction index */
    return pa->depth[theInst];
}

int getInstDeps(ProgCtx ctx, unsigned int theInst, int *src1DepInst, int *src2DepInst) {
    const ProgAnalysis *pa = (const ProgAnalysis *)ctx;
    /* On any failure nothing is written through the output pointers */
    if (pa == NULL || theInst >= pa->numOfInsts ||
        src1DepInst == NULL || src2DepInst == NULL)
        return -1;
    *src1DepInst = pa->src1Dep[theInst];
    *src2DepInst = pa->src2Dep[theInst];
    return 0;
}

int getProgDepth(ProgCtx ctx) {
    const ProgAnalysis *pa = (const ProgAnalysis *)ctx;
    if (pa == NULL)
        return -1; /* invalid context */
    return pa->progDepth;
}
