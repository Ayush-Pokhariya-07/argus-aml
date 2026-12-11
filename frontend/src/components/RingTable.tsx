import { useState } from "react";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { ChevronDown, ChevronRight } from "lucide-react";

interface Ring {
  ring_id: string;
  risk_score: number;
  members: string[];
  pattern_types?: string[];
}

interface RingTableProps {
  rings: Ring[];
  onSelectRing: (ringId: string | null) => void;
  selectedRing: string | null;
}

const patternStyle: Record<string, string> = {
  cycle: "bg-primary/20 text-primary border-primary/30",
  smurfing: "bg-risk-high/20 text-risk-high border-risk-high/30",
  layered_shell: "bg-purple-500/20 text-purple-400 border-purple-500/30",
};

const RingTable = ({ rings, onSelectRing, selectedRing }: RingTableProps) => {
  const [expanded, setExpanded] = useState<Record<string, boolean>>({});

  const toggle = (id: string) => setExpanded((p) => ({ ...p, [id]: !p[id] }));

  return (
    <Card className="bg-card border-border overflow-hidden">
      <div className="px-4 py-3 border-b border-border">
        <h3 className="text-xs text-muted-foreground uppercase tracking-wider">Fraud Ring Intelligence</h3>
      </div>
      <div className="overflow-x-auto scrollbar-thin">
        <table className="w-full text-xs">
          <thead>
            <tr className="border-b border-border text-muted-foreground">
              <th className="text-left px-4 py-2 w-8"></th>
              <th className="text-left px-4 py-2">Ring ID</th>
              <th className="text-left px-4 py-2">Patterns</th>
              <th className="text-left px-4 py-2">Risk</th>
              <th className="text-left px-4 py-2">Members</th>
              <th className="text-left px-4 py-2 w-32">Risk Bar</th>
            </tr>
          </thead>
          <tbody>
            {rings.map((ring) => (
              <>
                <tr
                  key={ring.ring_id}
                  className={`border-b border-border cursor-pointer transition-colors ${
                    selectedRing === ring.ring_id ? "bg-primary/5" : "hover:bg-elevated"
                  }`}
                  onClick={() => onSelectRing(selectedRing === ring.ring_id ? null : ring.ring_id)}
                >
                  <td className="px-4 py-2.5">
                    <button onClick={(e) => { e.stopPropagation(); toggle(ring.ring_id); }} className="text-muted-foreground hover:text-foreground">
                      {expanded[ring.ring_id] ? <ChevronDown className="w-3.5 h-3.5" /> : <ChevronRight className="w-3.5 h-3.5" />}
                    </button>
                  </td>
                  <td className="px-4 py-2.5 font-mono font-medium text-foreground">{ring.ring_id}</td>
                  <td className="px-4 py-2.5">
                    <div className="flex gap-1 flex-wrap">
                      {ring.pattern_types?.map((p) => (
                        <Badge key={p} variant="outline" className={`text-[10px] px-1.5 py-0 ${patternStyle[p] || "bg-muted text-muted-foreground border-border"}`}>
                          {p}
                        </Badge>
                      ))}
                    </div>
                  </td>
                  <td className="px-4 py-2.5 font-mono text-foreground">{ring.risk_score.toFixed(1)}</td>
                  <td className="px-4 py-2.5 text-muted-foreground">{ring.members.length}</td>
                  <td className="px-4 py-2.5">
                    <div className="w-full bg-border rounded-full h-1.5">
                      <div
                        className="h-1.5 rounded-full transition-all"
                        style={{
                          width: `${ring.risk_score}%`,
                          backgroundColor: ring.risk_score >= 80 ? "hsl(2, 93%, 63%)" : ring.risk_score >= 60 ? "hsl(27, 86%, 59%)" : ring.risk_score >= 40 ? "hsl(44, 74%, 57%)" : "hsl(131, 50%, 48%)",
                        }}
                      />
                    </div>
                  </td>
                </tr>
                {expanded[ring.ring_id] && (
                  <tr key={`${ring.ring_id}-exp`} className="border-b border-border">
                    <td colSpan={6} className="px-8 py-3 bg-elevated">
                      <div className="flex flex-wrap gap-1.5">
                        {ring.members.map((m) => (
                          <span key={m} className="px-2 py-0.5 rounded bg-card border border-border font-mono text-[10px] text-muted-foreground">
                            {m}
                          </span>
                        ))}
                      </div>
                    </td>
                  </tr>
                )}
              </>
            ))}
            {rings.length === 0 && (
              <tr>
                <td colSpan={6} className="px-4 py-8 text-center text-muted-foreground">No fraud rings detected</td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </Card>
  );
};

export default RingTable;
