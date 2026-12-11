// ARGUS — C++20 Graph Topology Engine (Bounded Cycle & Smurf Funnel Detection)
// Compile: g++ -O3 -std=c++20 cpp_engine/engine.cpp -o cpp_engine/engine

#include <algorithm>
#include <chrono>
#include <cstdint>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <stdexcept>
#include <string>
#include <unordered_map>
#include <unordered_set>
#include <vector>

struct Transaction { std::string tx_id, receiver; double amount; int64_t timestamp; };
using AdjList = std::unordered_map<std::string, std::vector<Transaction>>;
constexpr int64_t CYCLE_WINDOW_SEC = 72 * 3600, SMURF_WINDOW_SEC = 48 * 3600;

// Convert "YYYY-MM-DDTHH:MM:SS" or "YYYY-MM-DD HH:MM:SS" to UTC epoch seconds.
static int64_t parse_epoch(const std::string& ts) {
    if (ts.size() < 19 || ts[4] != '-' || ts[7] != '-' ||
        (ts[10] != 'T' && ts[10] != ' ') || ts[13] != ':' || ts[16] != ':')
        return -1;
    try {
        int y = std::stoi(ts.substr(0, 4)), m = std::stoi(ts.substr(5, 2)), d = std::stoi(ts.substr(8, 2));
        int H = std::stoi(ts.substr(11, 2)), M = std::stoi(ts.substr(14, 2)), S = std::stoi(ts.substr(17, 2));
        y -= (m <= 2);
        int64_t era = (y >= 0 ? y : y - 399) / 400, yoe = y - era * 400;
        int64_t doy = (153 * (m + (m > 2 ? -3 : 9)) + 2) / 5 + d - 1;
        int64_t days = era * 146097 + (yoe * 365 + yoe / 4 - yoe / 100 + doy) - 719468;
        return days * 86400 + H * 3600 + M * 60 + S;
    } catch (...) { return -1; }
}

// Parse first 5 CSV columns (supports quotes; ignores any extra trailing columns).
static bool parse_csv_fields(const std::string& line, std::string out[5]) {
    size_t col = 0, i = 0, n = line.size();
    while (col < 5 && i < n) {
        std::string val;
        if (line[i] == '"') {
            for (++i; i < n; ++i) {
                if (line[i] == '"' && i + 1 < n && line[i + 1] == '"') { val += '"'; ++i; }
                else if (line[i] == '"') { ++i; break; }
                else val += line[i];
            }
            if (i < n && line[i] == ',') ++i;
        } else {
            size_t start = i;
            while (i < n && line[i] != ',') ++i;
            val = line.substr(start, i - start);
            if (i < n && line[i] == ',') ++i;
        }
        while (!val.empty() && (val.back() == '\r' || val.back() == ' ')) val.pop_back();
        size_t lead = val.find_first_not_of(' ');
        out[col++] = (lead == std::string::npos) ? "" : val.substr(lead);
    }
    return col == 5;
}

static AdjList load_graph(const std::string& path) {
    std::ifstream in(path);
    if (!in) throw std::runtime_error("Cannot open CSV file: " + path);
    AdjList adj;
    std::string line, f[5];
    for (bool first = true; std::getline(in, line); ) {
        if (!line.empty() && line.back() == '\r') line.pop_back();
        if (line.empty() || !parse_csv_fields(line, f)) continue;
        if (first) { first = false; if (f[3] == "amount" || f[0] == "transaction_id") continue; }
        double amt = 0.0;
        try { amt = std::stod(f[3]); } catch (...) { continue; }
        int64_t ts = parse_epoch(f[4]);
        if (ts >= 0 && !f[1].empty() && !f[2].empty() && amt > 0.0) adj[f[1]].push_back({f[0], f[2], amt, ts});
    }
    for (auto& kv : adj) // Sort outgoing edges by timestamp for binary-search pruning
        std::sort(kv.second.begin(), kv.second.end(), [](const Transaction& a, const Transaction& b) { return a.timestamp < b.timestamp; });
    return adj;
}

// Canonicalize simple cycle (rotate to lex-smallest node) for duplicate-free counting.
static std::string canonical_cycle_key(const std::vector<std::string>& path) {
    size_t idx = static_cast<size_t>(std::distance(path.begin(), std::min_element(path.begin(), path.end())));
    std::string key;
    for (size_t i = 0; i < path.size(); ++i) key += (i ? "->" : "") + path[(idx + i) % path.size()];
    return key;
}

// Bounded DFS for simple directed cycles (length 3..6) with temporal & value-retention pruning.
static void dfs_cycles(const AdjList& adj, const std::string& start, const std::string& curr,
                       const Transaction& prev_tx, std::vector<std::string>& path,
                       std::unordered_set<std::string>& on_path,
                       std::unordered_set<std::string>& seen_cycles, std::unordered_set<std::string>& cycle_accounts) {
    auto it = adj.find(curr);
    if (it == adj.end()) return;
    const auto& edges = it->second;
    // Binary-search to first edge with timestamp >= prev_tx.timestamp (prunes time_diff < 0)
    auto edge_it = std::lower_bound(edges.begin(), edges.end(), prev_tx.timestamp,
        [](const Transaction& tx, int64_t t) { return tx.timestamp < t; });
    for (; edge_it != edges.end(); ++edge_it) {
        if (edge_it->timestamp - prev_tx.timestamp > CYCLE_WINDOW_SEC) break; // Prune time_diff > 72h
        if (edge_it->amount * 5.0 < prev_tx.amount * 4.0) continue;           // Prune (amount_out / amount_in) < 0.80
        if (edge_it->receiver == start) {
            if (path.size() >= 3 && path.size() <= 6 && seen_cycles.insert(canonical_cycle_key(path)).second)
                cycle_accounts.insert(path.begin(), path.end());
        } else if (path.size() < 6 && on_path.insert(edge_it->receiver).second) {
            path.push_back(edge_it->receiver);
            dfs_cycles(adj, start, edge_it->receiver, *edge_it, path, on_path, seen_cycles, cycle_accounts);
            path.pop_back();
            on_path.erase(edge_it->receiver);
        }
    }
}

// Flag receivers receiving >= 10 distinct senders with amounts in [8500, 9900] within 48h.
static std::vector<std::string> detect_smurf_funnels(const AdjList& adj) {
    struct InEvent { int64_t ts; std::string sender; };
    std::unordered_map<std::string, std::vector<InEvent>> incoming;
    for (const auto& kv : adj)
        for (const auto& tx : kv.second)
            if (tx.amount >= 8500.0 && tx.amount <= 9900.0)
                incoming[tx.receiver].push_back({tx.timestamp, kv.first});
    std::vector<std::string> flagged;
    for (auto& kv : incoming) {
        auto& evs = kv.second;
        if (evs.size() < 10) continue;
        std::sort(evs.begin(), evs.end(), [](const InEvent& a, const InEvent& b) { return a.ts < b.ts; });
        std::unordered_map<std::string, int> counts;
        for (size_t l = 0, r = 0; r < evs.size(); ++r) {
            ++counts[evs[r].sender];
            while (evs[r].ts - evs[l].ts > SMURF_WINDOW_SEC) {
                const std::string& old_s = evs[l++].sender;
                if (--counts[old_s] == 0) counts.erase(old_s);
            }
            if (counts.size() >= 10) { flagged.push_back(kv.first); break; }
        }
    }
    std::sort(flagged.begin(), flagged.end());
    return flagged;
}

static void print_json_array(const std::vector<std::string>& items) {
    std::cout << '[';
    for (size_t i = 0; i < items.size(); ++i) {
        if (i) std::cout << ',';
        std::cout << '"';
        for (char c : items[i]) { if (c == '"' || c == '\\') std::cout << '\\'; std::cout << c; }
        std::cout << '"';
    }
    std::cout << ']';
}

int main(int argc, char** argv) {
    if (argc < 2) { std::cerr << "Usage: " << argv[0] << " <transactions.csv>\n"; return 1; }
    AdjList adj;
    try { adj = load_graph(argv[1]); } catch (const std::exception& e) { std::cerr << e.what() << "\n"; return 1; }

    auto t0 = std::chrono::high_resolution_clock::now();
    std::unordered_set<std::string> seen_cycles, cycle_acct_set;
    for (const auto& kv : adj)
        for (const auto& first_tx : kv.second) {
            if (first_tx.receiver == kv.first) continue;
            std::vector<std::string> path{kv.first, first_tx.receiver};
            std::unordered_set<std::string> on_path{kv.first, first_tx.receiver};
            dfs_cycles(adj, kv.first, first_tx.receiver, first_tx, path, on_path, seen_cycles, cycle_acct_set);
        }
    std::vector<std::string> cycle_accounts(cycle_acct_set.begin(), cycle_acct_set.end());
    std::sort(cycle_accounts.begin(), cycle_accounts.end());
    auto smurf_accounts = detect_smurf_funnels(adj);
    double latency_ms = std::chrono::duration<double, std::milli>(std::chrono::high_resolution_clock::now() - t0).count();

    std::cout << "{\"cycle_accounts\":"; print_json_array(cycle_accounts);
    std::cout << ",\"smurf_accounts\":"; print_json_array(smurf_accounts);
    std::cout << ",\"cycles_found\":" << seen_cycles.size()
              << ",\"latency_ms\":" << std::fixed << std::setprecision(3) << latency_ms << "}\n";
    return 0;
}
