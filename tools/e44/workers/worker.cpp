#include <algorithm>
#include <array>
#include <cstdint>
#include <iostream>
#include <string>

uint64_t backlog(uint32_t x, uint32_t n) {
    uint64_t total = 0;
    int q = 0;
    for (uint32_t i = 0; i < n; ++i) {
        x = x * 1664525u + 1013904223u;
        q = std::clamp(q + int(x >> 28) - 7 - int((x >> 20) & 1), 0, 127);
        total += q;
    }
    return total;
}

uint64_t bins(uint32_t x, uint32_t n) {
    std::array<uint64_t, 256> hits{};
    for (uint32_t i = 0; i < n; ++i) {
        x = x * 1664525u + 1013904223u;
        ++hits[x >> 24];
    }
    uint64_t total = 0;
    for (auto h : hits) total += h * h;
    return total;
}

int main() {
    std::ios::sync_with_stdio(false);
    std::cin.tie(nullptr);
    std::string kind;
    uint32_t id, seed, n;
    while (std::cin >> id >> kind >> seed >> n) {
        auto value = kind == "bins" ? bins(seed, n) : backlog(seed, n);
        std::cout << id << ' ' << value << '\n' << std::flush;
    }
}
