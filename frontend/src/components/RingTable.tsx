import { Fragment, useState } from "react";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ChevronDown, ChevronRight, Lock } from "lucide-react";
import { getRiskBadge } from "@/lib/risk";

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
  frozenAccounts?: Set<string>;
  onFreezeRing?: (accountIds: string[]) => Promise<void> | void;
  onUnfreezeRing?: (accountIds: string[]) => Promise<void> | void;
  freezingRing?: boolean;
}

const patternStyle: Record<string, string> = {
  cycle: "bg-primary/20 text-primary border-primary/30",
  smurfing: "bg-risk-high/20 text-risk-high border-risk-high/30",
  layered_shell: "bg-purple-500/20 text-purple-400 border-purple-500/30",
};

const RingTable = ({
  rings,
  onSelectRing,
  selectedRing,
  frozenAccounts,
  onFreezeRing,
  onUnfreezeRing,
  freezingRing = false,
}: RingTableProps) => {
  const [expanded, setExpanded] = useState<Record<string, boolean>>({});

  const toggle = (id: string) => setExpanded((p) => ({ ...p, [id]: !p[id] }));
  const totalFrozen = frozenAccounts?.size ?? 0;

  return (
    <Card className="bg-card border-border overflow-hidden">
      <div className="px-4 py-3 border-b border-border flex items-center justify-between gap-2">
        <h3 className="text-xs text-muted-foreground uppercase tracking-wider">Fraud Ring Intelligence</h3>
        <Badge
          variant="outline"
          className={`text-[10px] px-2 py-0.5 font-mono gap-1 ${
            totalFrozen > 0
              ? "bg-slate-800/80 text-slate-200 border-slate-500"
              : "bg-elevated text-muted-foreground border-border"
          }`}
        >
          <Lock className="w-3 h-3" />
          {totalFrozen} Frozen
        </Badge>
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
            {rings.map((ring) => {
              const risk = getRiskBadge(ring.risk_score);
              const frozenInRing = frozenAccounts
                ? ring.members.filter((m) => frozenAccounts.has(m)).length
                : 0;
              const allRingFrozen = ring.members.length > 0 && frozenInRing === ring.members.length;

              return (
                <Fragment key={ring.ring_id}>
                  <tr
                    className={`border-b border-border cursor-pointer transition-colors ${
                      selectedRing === ring.ring_id ? "bg-primary/5" : "hover:bg-elevated"
                    }`}
                    onClick={() => onSelectRing(selectedRing === ring.ring_id ? null : ring.ring_id)}
                  >
                    <td className="px-4 py-2.5">
                      <button
                        onClick={(e) => {
                          e.stopPropagation();
                          toggle(ring.ring_id);
                        }}
                        className="text-muted-foreground hover:text-foreground"
                      >
                        {expanded[ring.ring_id] ? (
                          <ChevronDown className="w-3.5 h-3.5" />
                        ) : (
                          <ChevronRight className="w-3.5 h-3.5" />
                        )}
                      </button>
                    </td>
                    <td className="px-4 py-2.5 font-mono font-medium text-foreground">
                      <div className="flex items-center gap-1.5">
                        <span>{ring.ring_id}</span>
                        {allRingFrozen && (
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
                    <td className="px-4 py-2.5">
                      <div className="flex gap-1 flex-wrap">
                        {ring.pattern_types?.map((p) => (
                          <Badge
                            key={p}
                            variant="outline"
                            className={`text-[10px] px-1.5 py-0 ${
                              patternStyle[p] || "bg-muted text-muted-foreground border-border"
                            }`}
                          >
                            {p}
                          </Badge>
                        ))}
                      </div>
                    </td>
                    <td className="px-4 py-2.5">
                      <Badge variant="outline" className={`text-[10px] px-1.5 py-0 font-mono ${risk.className}`}>
                        {ring.risk_score.toFixed(1)} · {risk.label}
                      </Badge>
                    </td>
                    <td className="px-4 py-2.5 text-muted-foreground">{ring.members.length}</td>
                    <td className="px-4 py-2.5">
                      <div className="w-full bg-border rounded-full h-1.5">
                        <div
                          className="h-1.5 rounded-full transition-all"
                          style={{
                            width: `${ring.risk_score}%`,
                            backgroundColor: risk.barColor,
                          }}
                        />
                      </div>
                    </td>
                  </tr>
                  {expanded[ring.ring_id] && (
                    <tr className="border-b border-border">
                      <td colSpan={6} className="px-8 py-3 bg-elevated">
                        <div className="flex items-center justify-between gap-2 pb-2 mb-2 border-b border-border/60 flex-wrap">
                          <div className="flex items-center gap-2">
                            <span className="font-mono font-semibold text-foreground">{ring.ring_id}</span>
                            <Badge variant="outline" className={`text-[10px] px-1.5 py-0 font-mono ${risk.className}`}>
                              {risk.label} ({ring.risk_score.toFixed(1)})
                            </Badge>
                            <span className="text-[11px] text-muted-foreground">
                              {frozenInRing}/{ring.members.length} frozen
                            </span>
                          </div>
                          {(onFreezeRing || onUnfreezeRing) && (
                            <Button
                              variant={allRingFrozen ? "outline" : "destructive"}
                              size="sm"
                              disabled={
                                freezingRing ||
                                (allRingFrozen ? !onUnfreezeRing : !onFreezeRing)
                              }
                              onClick={(e) => {
                                e.stopPropagation();
                                if (allRingFrozen) {
                                  onUnfreezeRing?.(ring.members);
                                } else {
                                  onFreezeRing?.(ring.members);
                                }
                              }}
                              className={`h-7 text-xs gap-1.5 ${
                                allRingFrozen
                                  ? "border-slate-500 text-slate-200 hover:bg-slate-800"
                                  : ""
                              }`}
                            >
                              {allRingFrozen ? (
                                freezingRing ? (
                                  "Unfreezing..."
                                ) : (
                                  "🔓 Unfreeze Ring"
                                )
                              ) : (
                                <>
                                  <Lock className="w-3 h-3" />
                                  {freezingRing ? "Freezing..." : "Freeze Entire Ring"}
                                </>
                              )}
                            </Button>
                          )}
                        </div>
                        <div className="flex flex-wrap gap-1.5">
                          {ring.members.map((m) => {
                            const isFrozen = frozenAccounts?.has(m) ?? false;
                            return (
                              <span
                                key={m}
                                className={`px-2 py-0.5 rounded font-mono text-[10px] border ${
                                  isFrozen
                                    ? "bg-slate-800 border-slate-500 text-slate-200"
                                    : "bg-card border-border text-muted-foreground"
                                }`}
                              >
                                {isFrozen ? `🔒 ${m}` : m}
                              </span>
                            );
                          })}
                        </div>
                      </td>
                    </tr>
                  )}
                </Fragment>
              );
            })}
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
