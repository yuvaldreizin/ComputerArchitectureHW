/* API-level test harness: parses the trace with strtoul (correct for full
 * 32-bit addresses on any platform) and drives the implementation directly
 * through bp_api.h. Output format is byte-identical to the provided bp_main.c
 * so it can be diffed against reference .out files. This avoids the provided
 * main's strtol() clamping of addresses >= 0x80000000 on LLP64 (Windows). */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdbool.h>
#include "bp_api.h"

int main(int argc, char **argv) {
    if (argc < 2) { fprintf(stderr, "usage: %s <trace>\n", argv[0]); return 1; }
    FILE *trace = fopen(argv[1], "r");
    if (!trace) { fprintf(stderr, "cannot open trace\n"); return 2; }

    char line[1024];
    if (fgets(line, sizeof(line), trace) == NULL) { return 3; }

    char *e[7];
    e[0] = strtok(line, " ");
    for (int i = 1; i < 7; ++i) e[i] = strtok(NULL, " \n");

    unsigned btbSize     = (unsigned) strtoul(e[0], NULL, 0);
    unsigned historySize = (unsigned) strtoul(e[1], NULL, 0);
    unsigned tagSize     = (unsigned) strtoul(e[2], NULL, 0);
    unsigned fsmState    = (unsigned) strtoul(e[3], NULL, 0);
    bool isGlobalHist  = (strcmp(e[4], "global_history") == 0);
    bool isGlobalTable = (strcmp(e[5], "global_tables") == 0);
    int  Shared = 0;
    if      (strcmp(e[6], "using_share_lsb") == 0) Shared = 1;
    else if (strcmp(e[6], "using_share_mid") == 0) Shared = 2;
    else                                           Shared = 0;

    if (BP_init(btbSize, historySize, tagSize, fsmState,
                isGlobalHist, isGlobalTable, Shared) < 0) {
        fprintf(stderr, "init failed\n"); return 8;
    }

    while (fgets(line, sizeof(line), trace) != NULL) {
        if (line[0] == '\n') break;
        char *t[3];
        t[0] = strtok(line, " ");
        for (int i = 1; i < 3; ++i) t[i] = strtok(NULL, " \n");
        if (!t[0] || !t[1] || !t[2]) break;
        uint32_t pc       = (uint32_t) strtoul(t[0], NULL, 0);
        uint32_t targetPc = (uint32_t) strtoul(t[2], NULL, 0);
        bool taken = (strcmp(t[1], "T") == 0);
        uint32_t dst = 0;
        printf("0x%x ", pc);
        printf("%c ", (BP_predict(pc, &dst) ? 'T' : 'N'));
        printf("0x%x\n", dst);
        BP_update(pc, targetPc, taken, dst);
    }

    SIM_stats stats;
    BP_GetStats(&stats);
    printf("flush_num: %d, br_num: %d, size: %db\n",
           stats.flush_num, stats.br_num, stats.size);
    fclose(trace);
    return 0;
}
