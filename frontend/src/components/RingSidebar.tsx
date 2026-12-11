import { Badge } from "@/components/ui/badge";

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
}

const patternColor: Record<string, string> = {
  cycle: "bg-primary/20 text-primary border-primary/30",
  smurfing: "bg-risk-high/20 text-risk-high border-risk-high/30",
  layered_shell: "bg-purple-500/20 text-purple-400 border-purple-500/30",
};

const RingSidebar = ({ rings, selectedRing, onSelectRing }: RingSidebarProps) => {
  return (
    <div className="space-y-1">
      <h3 className="text-xs text-muted-foreground uppercase tracking-wider mb-2 px-1">Fraud Rings</h3>
      {rings.length === 0 && (
        <p className="text-xs text-muted-foreground px-1">No rings detected</p>
      )}
      {rings.map((ring) => (
        <button
          key={ring.ring_id}
          onClick={() => onSelectRing(selectedRing === ring.ring_id ? null : ring.ring_id)}
          className={`w-full text-left px-3 py-2 rounded-md text-xs transition-colors ${
            selectedRing === ring.ring_id
              ? "bg-primary/10 border border-primary/30"
              : "hover:bg-elevated border border-transparent"
          }`}
        >
          <div className="flex items-center justify-between mb-1">
            <span className="font-mono font-medium text-foreground">{ring.ring_id}</span>
            <span className="font-mono text-muted-foreground">[{ring.members.length}]</span>
          </div>
          <div className="flex items-center gap-1.5 flex-wrap">
            {ring.pattern_types?.map((p) => (
              <Badge key={p} variant="outline" className={`text-[10px] px-1.5 py-0 ${patternColor[p] || "bg-muted text-muted-foreground border-border"}`}>
                {p}
              </Badge>
            ))}
            <span className="font-mono text-muted-foreground ml-auto">{ring.risk_score.toFixed(1)}</span>
          </div>
        </button>
      ))}
    </div>
  );
};

export default RingSidebar;
