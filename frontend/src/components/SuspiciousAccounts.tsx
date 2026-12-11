import { useState, useMemo } from "react";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Search, ArrowUpDown, Lock } from "lucide-react";
import { getRiskBadge } from "@/lib/risk";

interface Account {
  account_id: string;
  score: number;
  ring_id?: string;
  patterns?: string[];
}

interface SuspiciousAccountsProps {
  accounts: Account[];
  selectedRing: string | null;
  onSelectAccount: (account: Account) => void;
  frozenAccounts?: Set<string>;
}

const SuspiciousAccounts = ({ accounts, selectedRing, onSelectAccount, frozenAccounts }: SuspiciousAccountsProps) => {
  const [search, setSearch] = useState("");
  const [sortAsc, setSortAsc] = useState(false);

  const filtered = useMemo(() => {
    let list = accounts;
    if (selectedRing) list = list.filter((a) => a.ring_id === selectedRing);
    if (search) list = list.filter((a) => a.account_id.toLowerCase().includes(search.toLowerCase()));
    return [...list].sort((a, b) => (sortAsc ? a.score - b.score : b.score - a.score));
  }, [accounts, selectedRing, search, sortAsc]);

  return (
    <Card className="bg-card border-border overflow-hidden">
      <div className="px-4 py-3 border-b border-border flex items-center justify-between gap-3">
        <h3 className="text-xs text-muted-foreground uppercase tracking-wider whitespace-nowrap">Suspicious Accounts</h3>
        <div className="relative max-w-[200px]">
          <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-muted-foreground" />
          <Input
            placeholder="Search..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="h-7 text-xs pl-8 bg-elevated border-border"
          />
        </div>
      </div>
      <div className="overflow-x-auto scrollbar-thin max-h-[300px] overflow-y-auto">
        <table className="w-full text-xs">
          <thead className="sticky top-0 bg-card">
            <tr className="border-b border-border text-muted-foreground">
              <th className="text-left px-4 py-2">Account ID</th>
              <th className="text-left px-4 py-2 cursor-pointer select-none" onClick={() => setSortAsc(!sortAsc)}>
                <span className="flex items-center gap-1">Score <ArrowUpDown className="w-3 h-3" /></span>
              </th>
              <th className="text-left px-4 py-2">Tier</th>
              <th className="text-left px-4 py-2">Ring</th>
              <th className="text-left px-4 py-2">Patterns</th>
            </tr>
          </thead>
          <tbody>
            {filtered.map((a) => {
              const tier = getRiskBadge(a.score);
              const isFrozen = frozenAccounts?.has(a.account_id) ?? false;
              return (
                <tr
                  key={a.account_id}
                  className="border-b border-border cursor-pointer hover:bg-elevated transition-colors"
                  onClick={() => onSelectAccount(a)}
                >
                  <td className="px-4 py-2.5 font-mono font-medium text-foreground">
                    <div className="flex items-center gap-1.5">
                      <span>{isFrozen ? `🔒 ${a.account_id}` : a.account_id}</span>
                      {isFrozen && (
                        <Badge
                          variant="outline"
                          className="text-[10px] px-1.5 py-0 bg-slate-800 text-slate-200 border-slate-500 gap-1"
                        >
                          <Lock className="w-2.5 h-2.5" />
                          FROZEN
                        </Badge>
                      )}
                    </div>
                  </td>
                  <td className="px-4 py-2.5 font-mono text-foreground">{a.score.toFixed(1)}</td>
                  <td className="px-4 py-2.5">
                    <Badge variant="outline" className={`text-[10px] px-1.5 py-0 ${tier.className}`}>{tier.label}</Badge>
                  </td>
                  <td className="px-4 py-2.5 font-mono text-primary">{a.ring_id || "—"}</td>
                  <td className="px-4 py-2.5">
                    <div className="flex gap-1 flex-wrap">
                      {a.patterns?.slice(0, 2).map((p) => (
                        <span key={p} className="px-1.5 py-0 rounded bg-elevated border border-border text-[10px] text-muted-foreground">{p}</span>
                      ))}
                      {(a.patterns?.length || 0) > 2 && (
                        <span className="text-[10px] text-muted-foreground">+{(a.patterns?.length || 0) - 2}</span>
                      )}
                    </div>
                  </td>
                </tr>
              );
            })}
            {filtered.length === 0 && (
              <tr>
                <td colSpan={5} className="px-4 py-8 text-center text-muted-foreground">No suspicious accounts found</td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </Card>
  );
};

export default SuspiciousAccounts;
