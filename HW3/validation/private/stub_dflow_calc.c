/* THROWAWAY STUB - NOT AN IMPLEMENTATION.
 *
 * Purpose: allow the validator to compile/link-check api_harness.c BEFORE the
 * real dflow_calc.c exists. It implements the five public functions with
 * deliberately useless behavior (most checks will FAIL against it - that is
 * expected and irrelevant). It must NEVER be linked into any graded artifact
 * or presented as an implementation.
 */
#include <stdlib.h>
#include "dflow_calc.h"

ProgCtx analyzeProg(const unsigned int opsLatency[], const InstInfo progTrace[],
                    unsigned int numOfInsts)
{
    (void)opsLatency; (void)progTrace; (void)numOfInsts;
    return malloc(1); /* non-NULL dummy context */
}

void freeProgCtx(ProgCtx ctx)
{
    free(ctx);
}

int getInstDepth(ProgCtx ctx, unsigned int theInst)
{
    (void)ctx; (void)theInst;
    return -1;
}

int getInstDeps(ProgCtx ctx, unsigned int theInst, int *src1DepInst, int *src2DepInst)
{
    (void)ctx; (void)theInst; (void)src1DepInst; (void)src2DepInst;
    return -1;
}

int getProgDepth(ProgCtx ctx)
{
    (void)ctx;
    return -1;
}
