import { Badge } from "@/components/ui/badge";
import { getRiskBadge } from "@/lib/risk";
import { Lock } from "lucide-react";

interface Ring {
  ring_id: string;
  risk_score: number;
  members: string[];
  pattern_types?: string[];
}

interface RingSidebarProps {
  rings: Ring[];
  selectedRing: string | null;
  onSelectRing: (ringId: string | null) => void;
  frozenAccounts?: Set<string>;
}

const patternColor: Record<string, string> = {
  cycle: "bg-primary/20 text-primary border-primary/30",
  smurfing: "bg-risk-high/20 text-risk-high border-risk-high/30",
  layered_shell: "bg-purple-500/20 text-purple-400 border-purple-500/30",
};

const RingSidebar = ({ rings, selectedRing, onSelectRing, frozenAccounts }: RingSidebarProps) => {
  return (
    <div className="space-y-1">
      <h3 className="text-xs text-muted-foreground uppercase tracking-wider mb-2 px-1">Fraud Rings</h3>
      {rings.length === 0 && (
        <p className="text-xs text-muted-foreground px-1">No rings detected</p>
      )}
      {rings.map((ring) => {
        const risk = getRiskBadge(ring.risk_score);
        const allFrozen =
          ring.members.length > 0 &&
          !!frozenAccounts &&
          ring.members.every((m) => frozenAccounts.has(m));

        return (
          <button
            key={ring.ring_id}
            onClick={() => onSelectRing(selectedRing === ring.ring_id ? null : ring.ring_id)}
            className={`w-full text-left px-3 py-2 rounded-md text-xs transition-colors ${
              selectedRing === ring.ring_id
                ? "bg-primary/10 border border-primary/30"
                : "hover:bg-elevated border border-transparent"
            }`}
          >
            <div className="flex items-center justify-between mb-1 gap-1.5">
              <div className="flex items-center gap-1.5 min-w-0">
                <span className="font-mono font-medium text-foreground truncate">{ring.ring_id}</span>
                {allFrozen && (
                  <Badge
                    variant="outline"
                    className="text-[9px] px-1 py-0 bg-slate-800 text-slate-200 border-slate-500 gap-0.5 shrink-0"
                  >
                    <Lock className="w-2.5 h-2.5" />
                    FROZEN
                  </Badge>
                )}
              </div>
              <span className="font-mono text-muted-foreground shrink-0">[{ring.members.length}]</span>
            </div>
            <div className="flex items-center gap-1.5 flex-wrap">
              {ring.pattern_types?.map((p) => (
                <Badge key={p} variant="outline" className={`text-[10px] px-1.5 py-0 ${patternColor[p] || "bg-muted text-muted-foreground border-border"}`}>
                  {p}
                </Badge>
              ))}
              <Badge variant="outline" className={`text-[10px] px-1.5 py-0 font-mono ml-auto ${risk.className}`}>
                {ring.risk_score.toFixed(1)}
              </Badge>
            </div>
          </button>
        );
      })}
    </div>
  );
};

export default RingSidebar;
