"""One response per job. Inputs come from the trusted FIFO broker."""

import sys


def backlog(x, n):
    total = q = 0
    for _ in range(n):
        x = (x * 1664525 + 1013904223) & 0xFFFFFFFF
        q += (x >> 28) - 7 - ((x >> 20) & 1)
        if q < 0:
            q = 0
        elif q > 127:
            q = 127
        total += q
    return total


def bins(x, n):
    hits = [0] * 256
    for _ in range(n):
        x = (x * 1664525 + 1013904223) & 0xFFFFFFFF
        hits[x >> 24] += 1
    return sum(h * h for h in hits)


if __name__ == "__main__":
    for line in sys.stdin:
        ident, kind, seed, n = line.split()
        job = bins if kind == "bins" else backlog
        print(ident, job(int(seed), int(n)), flush=True)
