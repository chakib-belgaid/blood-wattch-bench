// Unscored cross-check. Use a stream of arrivals and service credits rather
// than recomputing the bounded update, and incremental differences of squares.
#include <inttypes.h>
#include <stdio.h>
#include <string.h>

int main(void) {
    char kind[20];
    uint64_t id, x, n;
    while (scanf("%" SCNu64 " %19s %" SCNu64 " %" SCNu64, &id, kind, &x, &n) == 4) {
        uint64_t score = 0, bins[256] = {0}, waiting = 0;
        int hist = strcmp(kind, "bins") == 0;
        while (n--) {
            x = (1664525 * x + 1013904223) % 4294967296ULL;
            if (hist) {
                unsigned k = x / 16777216;
                score += 1 + 2 * bins[k]++;
            } else {
                waiting += x / 268435456;
                unsigned slots = 7 + (x / 1048576) % 2;
                waiting -= waiting < slots ? waiting : slots;
                if (waiting > 127) waiting = 127;
                score += waiting;
            }
        }
        printf("%" PRIu64 " %" PRIu64 "\n", id, score);
        fflush(stdout);
    }
}
