/* 046267 HW3 validation - API-contract harness (validator-private).
 *
 * Links against the compiled implementation object dflow_calc.o via the
 * public header dflow_calc.h ONLY. No implementation source consulted.
 *
 * Output discipline: every line this harness prints starts with "PASS ",
 * "FAIL " or "HARNESS_". The runner flags ANY other stdout/stderr line as
 * output produced by the analyzer itself (contract section 5: the analyzer
 * prints nothing).
 *
 * Exit code: 0 if all checks pass, 1 otherwise.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <limits.h>
#include "dflow_calc.h"

static int g_pass = 0, g_fail = 0;
static const int SENT = -777444;

static void check(const char *name, int ok, const char *fmt, long a, long b)
{
    if (ok) {
        ++g_pass;
        printf("PASS %s\n", name);
    } else {
        ++g_fail;
        printf("FAIL %s: ", name);
        printf(fmt ? fmt : "expected %ld got %ld", a, b);
        printf("\n");
    }
}

/* ---- official example1 (examples/example1.in with opcode1.dat) ---------- */
/* latencies 1,1,1,4,2,7 (opcodes 0..5), rest 0 */
static const unsigned int ex1_lat[MAX_OPS] = {1, 1, 1, 4, 2, 7};
static const InstInfo ex1_prog[10] = {
    {1, 2, 1, 3}, {1, 5, 1, 0}, {0, 4, 2, 0}, {5, 17, 2, 3}, {4, 14, 5, 2},
    {1, 5, 17, 5}, {0, 16, 17, 4}, {0, 17, 17, 2}, {3, 1, 5, 16}, {1, 1, 1, 17}
};
#define EX1_N 10
/* expected values: p0/p3/p5/p7/p9 + d3/d9 from examples/opcode1-example1.out;
 * remaining entries derived with the self-checked validator oracle */
static const int ex1_depth[EX1_N] = {0, 0, 1, 1, 1, 8, 8, 8, 9, 13};
static const int ex1_dep1[EX1_N] = {-1, -1, 0, 0, 1, 3, 3, 3, 5, 8};
static const int ex1_dep2[EX1_N] = {-1, -1, -1, -1, 0, 1, 2, 0, 6, 7};
#define EX1_PROGDEPTH 14

/* small chain for the second simultaneous context: lat op0=3, op1=5 */
static const unsigned int ch_lat[MAX_OPS] = {3, 5};
static const InstInfo ch_prog[4] = {
    {0, 1, 9, 9}, {1, 2, 1, 1}, {0, 3, 2, 2}, {1, 4, 3, 3}
};
static const int ch_depth[4] = {0, 3, 8, 11};
#define CH_PROGDEPTH 16

/* aliasing smoke: lat op0=5, op1=1 */
static const unsigned int al_lat[MAX_OPS] = {5, 1};
static const InstInfo al_prog[3] = {
    {0, 4, 4, 9}, {0, 4, 4, 9}, {1, 6, 4, 5}
};

/* opcode 31 / regs 0,31 / zero-latency boundary */
static const InstInfo bd_prog[4] = {
    {31, 1, 9, 9}, {0, 2, 1, 1}, {31, 31, 2, 2}, {7, 0, 31, 31}
};

static void query_ex1_against_expected(ProgCtx c, const char *tag, int reverse)
{
    int i, k, s1, s2, rc, bad = 0;
    char name[64];
    for (k = 0; k < EX1_N; ++k) {
        i = reverse ? (EX1_N - 1 - k) : k;
        if (getInstDepth(c, (unsigned)i) != ex1_depth[i]) ++bad;
        s1 = s2 = SENT;
        rc = getInstDeps(c, (unsigned)i, &s1, &s2);
        if (rc != 0 || s1 != ex1_dep1[i] || s2 != ex1_dep2[i]) ++bad;
    }
    snprintf(name, sizeof name, "%s", tag);
    check(name, bad == 0, "mismatching entries: %ld (of %ld)", (long)bad, (long)EX1_N);
}

int main(void)
{
    setvbuf(stdout, NULL, _IONBF, 0);
    printf("HARNESS_START\n");

    /* ---- const-input protection copies ---- */
    unsigned int lat_copy[MAX_OPS];
    InstInfo prog_copy[EX1_N];
    memcpy(lat_copy, ex1_lat, sizeof lat_copy);
    memcpy(prog_copy, ex1_prog, sizeof prog_copy);

    /* ---- 1. analyze official example1 ---- */
    ProgCtx c1 = analyzeProg(ex1_lat, ex1_prog, EX1_N);
    check("ex1_analyze_nonnull", c1 != PROG_CTX_NULL, "analyzeProg returned NULL (%ld,%ld)", 0, 0);
    if (c1 == PROG_CTX_NULL) {
        printf("HARNESS_TOTAL pass=%d fail=%d\n", g_pass, g_fail + 90);
        return 1;
    }
    check("ex1_progdepth", getProgDepth(c1) == EX1_PROGDEPTH,
          NULL, EX1_PROGDEPTH, getProgDepth(c1));
    query_ex1_against_expected(c1, "ex1_all_depths_deps", 0);

    /* ---- 2. repeated queries ---- */
    {
        int a = getInstDepth(c1, 5), b = getInstDepth(c1, 5), c = getInstDepth(c1, 5);
        int s1a = SENT, s2a = SENT, s1b = SENT, s2b = SENT;
        int r1 = getInstDeps(c1, 9, &s1a, &s2a);
        int r2 = getInstDeps(c1, 9, &s1b, &s2b);
        check("repeated_queries_stable",
              a == b && b == c && a == ex1_depth[5] &&
              r1 == 0 && r2 == 0 && s1a == s1b && s2a == s2b &&
              s1a == ex1_dep1[9] && s2a == ex1_dep2[9] &&
              getProgDepth(c1) == EX1_PROGDEPTH && getProgDepth(c1) == EX1_PROGDEPTH,
              "repeated queries diverged (%ld,%ld)", (long)a, (long)b);
    }

    /* ---- 3. reverse / non-sequential query order ---- */
    query_ex1_against_expected(c1, "ex1_reverse_order", 1);

    /* ---- 4. multiple simultaneous contexts ---- */
    {
        ProgCtx c2 = analyzeProg(ch_lat, ch_prog, 4);
        ProgCtx c3 = analyzeProg(ex1_lat, ex1_prog, EX1_N); /* same input, new ctx */
        check("multictx_analyze_nonnull", c2 != PROG_CTX_NULL && c3 != PROG_CTX_NULL,
              "second/third analyzeProg returned NULL (%ld,%ld)", 0, 0);
        if (c2 != PROG_CTX_NULL && c3 != PROG_CTX_NULL) {
            int bad = 0, i;
            /* interleave queries across the three live contexts */
            for (i = 0; i < 4; ++i) {
                if (getInstDepth(c2, (unsigned)i) != ch_depth[i]) ++bad;
                if (getInstDepth(c1, (unsigned)(i * 2)) != ex1_depth[i * 2]) ++bad;
                if (getInstDepth(c3, (unsigned)(i * 2 + 1)) != ex1_depth[i * 2 + 1]) ++bad;
            }
            if (getProgDepth(c2) != CH_PROGDEPTH) ++bad;
            if (getProgDepth(c1) != EX1_PROGDEPTH) ++bad;
            if (getProgDepth(c3) != EX1_PROGDEPTH) ++bad;
            check("multictx_interleaved", bad == 0, "mismatches: %ld (%ld)", (long)bad, 0);
            freeProgCtx(c2); /* free one context, others must stay valid */
            query_ex1_against_expected(c1, "ex1_valid_after_other_ctx_freed", 0);
            freeProgCtx(c3);
        }
    }

    /* ---- 5. empty trace (API-only; CLI cannot reach this) ---- */
    {
        InstInfo dummy[1] = {{0, 1, 1, 1}};
        ProgCtx ce = analyzeProg(ex1_lat, dummy, 0);
        check("empty_analyze_nonnull", ce != PROG_CTX_NULL, "NULL ctx for empty trace (%ld,%ld)", 0, 0);
        if (ce != PROG_CTX_NULL) {
            check("empty_progdepth_0", getProgDepth(ce) == 0, NULL, 0, getProgDepth(ce));
            check("empty_depth_query_-1", getInstDepth(ce, 0) == -1, NULL, -1, getInstDepth(ce, 0));
            int s1 = SENT, s2 = SENT;
            int rc = getInstDeps(ce, 0, &s1, &s2);
            check("empty_deps_query_-1_unmodified", rc == -1 && s1 == SENT && s2 == SENT,
                  "rc=%ld outs modified? s1/s2 sentinel kept=%ld", (long)rc,
                  (long)(s1 == SENT && s2 == SENT));
            freeProgCtx(ce);
        }
    }

    /* ---- 6. NULL ctx ---- */
    {
        int s1 = SENT, s2 = SENT;
        check("nullctx_depth_-1", getInstDepth(NULL, 0) == -1, NULL, -1, getInstDepth(NULL, 0));
        int rc = getInstDeps(NULL, 0, &s1, &s2);
        check("nullctx_deps_-1_unmodified", rc == -1 && s1 == SENT && s2 == SENT,
              "rc=%ld sentinels kept=%ld", (long)rc, (long)(s1 == SENT && s2 == SENT));
        check("nullctx_progdepth_-1", getProgDepth(NULL) == -1, NULL, -1, getProgDepth(NULL));
        freeProgCtx(NULL); /* must be a no-op */
        check("nullctx_free_noop", 1, NULL, 0, 0);
    }

    /* ---- 7. invalid instruction index ---- */
    {
        int s1 = SENT, s2 = SENT, rc;
        check("invidx_depth_n", getInstDepth(c1, EX1_N) == -1, NULL, -1, getInstDepth(c1, EX1_N));
        check("invidx_depth_uintmax", getInstDepth(c1, UINT_MAX) == -1, NULL, -1,
              getInstDepth(c1, UINT_MAX));
        rc = getInstDeps(c1, EX1_N, &s1, &s2);
        check("invidx_deps_n_unmodified", rc == -1 && s1 == SENT && s2 == SENT,
              "rc=%ld sentinels kept=%ld", (long)rc, (long)(s1 == SENT && s2 == SENT));
        s1 = SENT; s2 = SENT;
        rc = getInstDeps(c1, UINT_MAX, &s1, &s2);
        check("invidx_deps_uintmax_unmodified", rc == -1 && s1 == SENT && s2 == SENT,
              "rc=%ld sentinels kept=%ld", (long)rc, (long)(s1 == SENT && s2 == SENT));
    }

    /* ---- 8. NULL out-pointers ---- */
    {
        int a = SENT, b = SENT;
        check("nullout_src1", getInstDeps(c1, 0, NULL, &b) == -1 && b == SENT,
              "rc/mod: b kept=%ld (%ld)", (long)(b == SENT), 0);
        check("nullout_src2", getInstDeps(c1, 0, &a, NULL) == -1 && a == SENT,
              "rc/mod: a kept=%ld (%ld)", (long)(a == SENT), 0);
        check("nullout_both", getInstDeps(c1, 0, NULL, NULL) == -1, NULL, -1,
              getInstDeps(c1, 0, NULL, NULL));
    }

    /* ---- 9. exact status code 0 on success ---- */
    {
        int a = SENT, b = SENT;
        int rc = getInstDeps(c1, 0, &a, &b);
        check("deps_success_rc_exact_0", rc == 0, NULL, 0, rc);
    }

    /* ---- 10. aliasing dst==src at API level ---- */
    {
        ProgCtx ca = analyzeProg(al_lat, al_prog, 3);
        check("alias_nonnull", ca != PROG_CTX_NULL, "NULL (%ld,%ld)", 0, 0);
        if (ca != PROG_CTX_NULL) {
            int s1 = SENT, s2 = SENT;
            int rc = getInstDeps(ca, 1, &s1, &s2);
            check("alias_no_self_dep", rc == 0 && s1 == 0 && s2 == -1,
                  "got {%ld,%ld}", (long)s1, (long)s2);
            check("alias_depths", getInstDepth(ca, 0) == 0 && getInstDepth(ca, 1) == 5
                  && getInstDepth(ca, 2) == 10, "depths wrong (%ld,%ld)",
                  (long)getInstDepth(ca, 1), (long)getInstDepth(ca, 2));
            freeProgCtx(ca);
        }
    }

    /* ---- 11. opcode 31 / reg 0 / reg 31 / zero latency boundary ---- */
    {
        unsigned int lat[MAX_OPS];
        int k;
        for (k = 0; k < MAX_OPS; ++k) lat[k] = 0;   /* incl. zero-latency op 0, op 7 */
        lat[31] = 9;
        ProgCtx cb = analyzeProg(lat, bd_prog, 4);
        check("boundary_nonnull", cb != PROG_CTX_NULL, "NULL (%ld,%ld)", 0, 0);
        if (cb != PROG_CTX_NULL) {
            /* i0: op31 lat9 entry; i1: op0 lat0 reads r1(i0) depth 9;
               i2: op31 writes r31 reads r2(i1) depth 9; i3: op7 lat0 reads r31(i2) depth 18 */
            int ok = getInstDepth(cb, 0) == 0 && getInstDepth(cb, 1) == 9 &&
                     getInstDepth(cb, 2) == 9 && getInstDepth(cb, 3) == 18 &&
                     getProgDepth(cb) == 18;
            check("boundary_depths", ok, "pd=%ld d3=%ld", (long)getProgDepth(cb),
                  (long)getInstDepth(cb, 3));
            freeProgCtx(cb);
        }
    }

    /* ---- 12. const input arrays unmodified ---- */
    check("const_lat_unmodified", memcmp(lat_copy, ex1_lat, sizeof lat_copy) == 0,
          "opsLatency[] modified by analyzer (%ld,%ld)", 0, 0);
    check("const_prog_unmodified", memcmp(prog_copy, ex1_prog, sizeof prog_copy) == 0,
          "progTrace[] modified by analyzer (%ld,%ld)", 0, 0);

    /* ---- 13. free primary ctx, then const arrays again ---- */
    freeProgCtx(c1);
    check("const_unmodified_after_free",
          memcmp(lat_copy, ex1_lat, sizeof lat_copy) == 0 &&
          memcmp(prog_copy, ex1_prog, sizeof prog_copy) == 0,
          "inputs modified during freeProgCtx (%ld,%ld)", 0, 0);

    /* ---- 14. largest-practical trace through the interface: 1M chain ---- */
    {
        const unsigned n = 1000000u;
        unsigned i;
        unsigned int lat[MAX_OPS];
        for (i = 0; i < MAX_OPS; ++i) lat[i] = 1;
        InstInfo *big = malloc((size_t)n * sizeof(InstInfo));
        if (big == NULL) {
            check("large_1m_alloc", 0, "malloc failed (%ld,%ld)", 0, 0);
        } else {
            for (i = 0; i < n; ++i) {
                big[i].opcode = i % 32u;
                big[i].dstIdx = (int)((i + 1u) % 32u);
                big[i].src1Idx = i % 32u;
                big[i].src2Idx = i % 32u;
            }
            ProgCtx cl = analyzeProg(lat, big, n);
            check("large_1m_nonnull", cl != PROG_CTX_NULL, "NULL (%ld,%ld)", 0, 0);
            if (cl != PROG_CTX_NULL) {
                int ok = getInstDepth(cl, 0) == 0 &&
                         getInstDepth(cl, n / 2) == (int)(n / 2) &&
                         getInstDepth(cl, n - 1) == (int)(n - 1) &&
                         getProgDepth(cl) == (int)n;
                int s1 = SENT, s2 = SENT;
                int rc = getInstDeps(cl, n - 1, &s1, &s2);
                check("large_1m_values", ok && rc == 0 && s1 == (int)(n - 2) && s2 == (int)(n - 2),
                      "pd=%ld dep=%ld", (long)getProgDepth(cl), (long)s1);
                freeProgCtx(cl);
            }
            free(big);
        }
    }

    printf("HARNESS_TOTAL pass=%d fail=%d\n", g_pass, g_fail);
    return g_fail ? 1 : 0;
}
