// Inspect sites in the old tree only. Equal subtrees have identical results
// in a given round, so each distinct pair can cache its own successor.
#include <algorithm>
#include <charconv>
#include <cstdint>
#include <iostream>
#include <iterator>
#include <stdexcept>
#include <string_view>
#include <vector>

using Id = uint32_t;
struct Node {
    Id left, right, after;
    uint8_t depth;  // number of applications on the left edge, capped at 3
    bool active;    // at least one contractible site
};
constexpr Id unset = UINT32_MAX;
constexpr Id max_nodes = 16'000'000;
std::vector<Node> nodes{{0, 0, 0, 0, false}};
std::vector<Id> table(4096, 0);

size_t slot(Id a, Id b) {
    uint64_t x = (uint64_t(a) << 32) | b;
    x ^= x >> 30;
    x *= UINT64_C(0xbf58476d1ce4e5b9);
    x ^= x >> 27;
    x *= UINT64_C(0x94d049bb133111eb);
    x ^= x >> 31;
    size_t i = size_t(x) & (table.size() - 1);
    while (table[i] && (nodes[table[i]].left != a || nodes[table[i]].right != b))
        i = (i + 1) & (table.size() - 1);
    return i;
}

// An application (ab c) contracts here if ab = ((O a) b) and a is
// already one of the three shapes O, (O f), ((O p) q).
bool site(Id ab) {
    if (nodes[ab].depth != 2) return false;
    Id a = nodes[nodes[ab].left].right;
    return nodes[a].depth < 3;
}

Id pair_of(Id l, Id r) {
    if (nodes.size() * 3 > table.size() * 2) {
        table.assign(table.size() * 2, 0);
        for (Id j = 1; j < nodes.size(); ++j)
            table[slot(nodes[j].left, nodes[j].right)] = j;
    }
    size_t i = slot(l, r);
    if (table[i]) return table[i];
    Id n = Id(nodes.size());
    if (n >= max_nodes) throw std::runtime_error("node budget, unfinished");
    bool active = site(l) || nodes[l].active || nodes[r].active;
    uint8_t depth = uint8_t(std::min(3, int(nodes[l].depth) + 1));
    nodes.push_back({l, r, active ? unset : n, depth, active});
    return table[i] = n;
}

// Both old children have cached their successors. Keep indices or value copies
// across calls to pair_of, since allocating may move the nodes vector.
Id advance(Node t, bool snapshot) {
    Id c = nodes[t.right].after;
    if (!site(t.left)) return pair_of(nodes[t.left].after, c);
    auto ab = nodes[t.left];
    auto a = nodes[nodes[ab.left].right];
    Id b = nodes[ab.right].after;
    if (a.depth == 0) {
        // Snapshot mode copies b's old empty/pair header. Its child pointers
        // designate the same cells in the next tick.
        if (!snapshot || !ab.right) return b;
        auto old = nodes[ab.right];
        return pair_of(nodes[old.left].after, nodes[old.right].after);
    }
    if (a.depth == 1) {
        auto f = nodes[a.right].after;
        auto fc = pair_of(f, c);
        auto bc = pair_of(b, c);
        return pair_of(fc, bc);
    }
    auto p = nodes[nodes[a.left].right].after;
    auto q = nodes[a.right].after;
    return pair_of(pair_of(c, p), q);
}

Id round_of(Id root, bool snapshot) {
    std::vector<Id> todo{root};
    while (!todo.empty()) {
        Id i = todo.back();
        Node t = nodes[i];
        if (t.after != unset) {
            todo.pop_back();
        } else if (nodes[t.left].after == unset) {
            todo.push_back(t.left);
        } else if (nodes[t.right].after == unset) {
            todo.push_back(t.right);
        } else {
            Id result = advance(t, snapshot);
            nodes[i].after = result;
            todo.pop_back();
        }
    }
    return nodes[root].after;
}

size_t round_limit(std::string_view arg) {
    size_t n = 0;
    auto end = arg.data() + arg.size();
    auto result = std::from_chars(arg.data(), end, n);
    if (result.ec != std::errc{} || result.ptr != end)
        throw std::runtime_error("expected a nonnegative round limit");
    return n;
}

int main(int argc, char **argv) try {
    std::ios::sync_with_stdio(false);
    bool snapshot = argc > 2 && std::string_view(argv[2]) == "snapshot";
    if (argc > 3 || (argc > 2 && !snapshot)) throw std::runtime_error("wave [limit [snapshot]]");
    size_t rounds = 0, limit = argc > 1 ? round_limit(argv[1]) : 100'000;
    std::vector<Id> stack;
    std::vector<char> raw((std::istreambuf_iterator<char>(std::cin)), {});
    for (auto it = raw.rbegin(); it != raw.rend(); ++it) {
        if (*it == 0) {
            stack.push_back(0);
        } else if (*it == 1 && stack.size() >= 2) {
            Id a = stack.back();
            stack.pop_back();
            stack.back() = pair_of(a, stack.back());
        } else {
            throw std::runtime_error("bad tree");
        }
    }
    if (stack.size() != 1) throw std::runtime_error("incomplete tree");
    Id root = stack.back();
    stack.clear();
    while (nodes[root].active && rounds < limit) {
        root = round_of(root, snapshot);
        ++rounds;
    }
    std::cerr << "rounds=" << rounds << " distinct=" << nodes.size()
              << " normal=" << !nodes[root].active << '\n';
    if (nodes[root].active) return 2;
    stack.push_back(root);
    raw.clear();
    while (!stack.empty()) {
        Id i = stack.back();
        stack.pop_back();
        if (raw.size() >= 10'000'000) throw std::runtime_error("output budget");
        raw.push_back(i != 0);
        if (i) {
            stack.push_back(nodes[i].right);
            stack.push_back(nodes[i].left);
        }
    }
    std::cout.write(raw.data(), std::streamsize(raw.size()));
    return 0;
} catch (const std::exception& e) {
    std::cerr << e.what() << '\n';
    return 1;
}
