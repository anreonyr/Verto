// A demanded application keeps its result for all users. Storage management
// only traces live cells. It never examines the structure of a program.
#include <algorithm>
#include <cstdint>
#include <iostream>
#include <iterator>
#include <stdexcept>
#include <vector>

using Id = uint32_t;
struct Node {
    Id left = 0, right = 0;
    // 0, 1 and 2 expose O, O a and O a b. 3 means the head needs work.
    uint8_t degree = 0;
    bool mark = false;
};

constexpr Id max_nodes = 8'000'000;
std::vector<Node> cell(1);
std::vector<Id> todo, wait_for;
Id spare = 0;
uint64_t count_rule[3]{};
unsigned collections = 0;
size_t next_collect = 1'000'000;

Id pair_of(Id a, Id b) {
    Id i;
    if (spare) {
        i = spare;
        spare = cell[i].left;
    } else {
        if (cell.size() >= max_nodes) throw std::runtime_error("live storage limit");
        i = Id(cell.size());
        cell.emplace_back();
    }
    cell[i] = {a, b, uint8_t(std::min(3, int(cell[a].degree) + 1)), false};
    return i;
}

void collect() {
    ++collections;
    std::vector<Id> live(todo);
    live.insert(live.end(), wait_for.begin(), wait_for.end());
    while (!live.empty()) {
        auto i = live.back();
        live.pop_back();
        if (!i || cell[i].mark) continue;
        cell[i].mark = true;
        live.push_back(cell[i].left);
        live.push_back(cell[i].right);
    }

    // The left field of a dead node links to the next available slot.
    spare = 0;
    size_t free_count = 0;
    for (Id i = Id(cell.size()) - 1; i; --i) {
        if (cell[i].mark) {
            cell[i].mark = false;
        } else {
            cell[i].left = spare;
            spare = i;
            ++free_count;
        }
    }
    next_collect = std::max<size_t>(1'000'000, 2 * (cell.size() - free_count));
}

void expose(Id root) {
    wait_for.push_back(root);
    while (!wait_for.empty()) {
        Id i = wait_for.back();
        if (cell[i].degree < 3) {
            wait_for.pop_back();
            continue;
        }
        Id fn = cell[i].left;
        if (cell[fn].degree == 3) {
            wait_for.push_back(fn);
            continue;
        }
        if (cell[fn].degree < 2) {
            cell[i].degree = cell[fn].degree + 1;
            continue;
        }

        // i = (((O a) b) c). Force only the parts needed by the rule.
        Id a = cell[cell[fn].left].right, b = cell[fn].right, c = cell[i].right;
        auto d = cell[a].degree;
        if (d == 3) {
            wait_for.push_back(a);
            continue;
        }
        if (d == 0 && cell[b].degree == 3) {
            wait_for.push_back(b);
            continue;
        }

        // Collect before the contraction so its temporary cells stay live.
        // The sharing rule needs room for two new applications at once.
        bool near_limit = d && cell.size() + 2 > max_nodes && (!spare || !cell[spare].left);
        if (near_limit || (!spare && cell.size() >= next_collect)) collect();
        if (++count_rule[d] > 1'800'000'000ULL)
            throw std::runtime_error("step limit, unfinished");
        if (d == 0) {              // O O b c -> b
            cell[i] = cell[b];
        } else if (d == 1) {       // O (O f) b c -> (f c) (b c)
            Id fc = pair_of(cell[a].right, c);
            Id bc = pair_of(b, c);
            cell[i] = {fc, bc, 3, false};
        } else {                   // O (O p q) b c -> c p q
            Id cp = pair_of(c, cell[cell[a].left].right);
            cell[i] = {cp, cell[a].right, 3, false};
        }
    }
}

int main() try {
    std::ios::sync_with_stdio(false);
    std::vector<char> raw((std::istreambuf_iterator<char>(std::cin)), {});
    for (auto it = raw.rbegin(); it != raw.rend(); ++it) {
        if (*it == 0) {
            todo.push_back(0);
        } else if (*it == 1 && todo.size() >= 2) {
            Id a = todo.back();
            todo.pop_back();
            todo.back() = pair_of(a, todo.back());
        } else {
            throw std::runtime_error("bad tree");
        }
    }
    if (todo.size() != 1) throw std::runtime_error("incomplete tree");
    raw.clear();
    while (!todo.empty()) {
        Id x = todo.back();
        todo.pop_back();
        expose(x);
        if (raw.size() >= 10'000'000) throw std::runtime_error("output limit");
        bool pair = cell[x].degree != 0;
        raw.push_back(pair);
        if (pair) {
            todo.push_back(cell[x].right);
            todo.push_back(cell[x].left);
        }
    }
    std::cerr << "empty=" << count_rule[0] << " share=" << count_rule[1]
              << " pair=" << count_rule[2] << " slots=" << cell.size()
              << " gc=" << collections << '\n';
    std::cout.write(raw.data(), std::streamsize(raw.size()));
    return 0;
} catch (const std::exception& e) {
    std::cerr << e.what() << '\n';
    return 1;
}
