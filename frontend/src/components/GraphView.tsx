import { useEffect, useRef, useState, useMemo } from "react";
import cytoscape, { Core } from "cytoscape";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Maximize, RotateCcw, Tag, Network, Focus, Lock } from "lucide-react";
import AccountTooltip from "./AccountTooltip";
import { getRiskBadge } from "@/lib/risk";

interface Ring {
  ring_id: string;
  members: string[];
  pattern_types?: string[];
  risk_score: number;
}

interface GraphViewProps {
  elements: any[];
  rings: Ring[];
  selectedRing: string | null;
  selectedAccount: any;
  onSelectAccount: (account: any) => void;
  onClearAccount: () => void;
  onReady?: () => void;
  frozenAccounts?: Set<string>;
  onFreezeRing?: (accountIds: string[]) => Promise<void> | void;
  onUnfreezeRing?: (accountIds: string[]) => Promise<void> | void;
  freezingRing?: boolean;
  onSelectRing?: (ringId: string | null) => void;
}

const getNodeColor = (score: number) => {
  if (score >= 80) return "#f85149";
  if (score >= 60) return "#f0883e";
  if (score >= 40) return "#e3b341";
  if (score >= 20) return "#3fb950";
  return "#8b949e";
};

const getRingBorderColor = (patternTypes: string[] = []) => {
  if (patternTypes.includes("cycle")) return "#58a6ff";
  if (patternTypes.includes("smurfing")) return "#f0883e";
  if (patternTypes.includes("layered_shell")) return "#bc8cff";
  return "#58a6ff";
};

const patternBadgeStyle: Record<string, string> = {
  cycle: "bg-primary/20 text-primary border-primary/30",
  smurfing: "bg-risk-high/20 text-risk-high border-risk-high/30",
  layered_shell: "bg-purple-500/20 text-purple-400 border-purple-500/30",
};

const FROZEN_BORDER_COLOR = "#334155";
const FROZEN_BORDER_WIDTH = 6;

const GraphView = ({
  elements,
  rings,
  selectedRing,
  selectedAccount,
  onSelectAccount,
  onClearAccount,
  onReady,
  frozenAccounts,
  onFreezeRing,
  onUnfreezeRing,
  freezingRing = false,
  onSelectRing,
}: GraphViewProps) => {
  const containerRef = useRef<HTMLDivElement>(null);
  const cyRef = useRef<Core | null>(null);
  const showLabelsRef = useRef(true);
  const frozenSet = useMemo(() => frozenAccounts ?? new Set<string>(), [frozenAccounts]);
  const frozenAccountsRef = useRef<Set<string>>(frozenSet);
  frozenAccountsRef.current = frozenSet;

  const [viewMode, setViewMode] = useState<"rings" | "all">("rings");

  // nodeId → ring info
  const nodeRingMap = useMemo(() => {
    const map: Record<string, { ring_id: string; pattern_types: string[] }> = {};
    for (const ring of rings) {
      for (const m of ring.members) {
        if (!map[m]) map[m] = { ring_id: ring.ring_id, pattern_types: ring.pattern_types || [] };
      }
    }
    return map;
  }, [rings]);

  const ringNodeIds = useMemo(() => new Set(Object.keys(nodeRingMap)), [nodeRingMap]);
  const activeRing = useMemo(
    () => (selectedRing ? rings.find((r) => r.ring_id === selectedRing) ?? null : null),
    [rings, selectedRing]
  );

  // Count of visible nodes per mode (for badge)
  const ringNodeCount = ringNodeIds.size;
  const allNodeCount = elements.filter((e) => !e.data?.source).length;

  // ── Initialize graph ONCE when elements change ───────────────────────
  useEffect(() => {
    if (!containerRef.current || elements.length === 0) return;
    cyRef.current?.destroy();

    const cy = cytoscape({
      container: containerRef.current,
      elements,
      style: [
        {
          selector: "node",
          style: {
            "background-color": (ele: any) => getNodeColor(ele.data("score") || 0),
            width: (ele: any) => 24 + ((ele.data("score") || 0) / 100) * 28,
            height: (ele: any) => 24 + ((ele.data("score") || 0) / 100) * 28,
            label: (ele: any) => {
              if (!showLabelsRef.current) return "";
              const id = ele.data("id");
              const base = ele.data("label") || id;
              const isFrozen = ele.data("frozen") || frozenAccountsRef.current.has(id);
              return isFrozen ? `🔒 ${base}` : base;
            },
            "font-size": "9px",
            color: "#e6edf3",
            "text-valign": "bottom",
            "text-margin-y": 6,
            "text-outline-width": 2,
            "text-outline-color": "#0d1117",
            "border-width": (ele: any) => {
              const id = ele.data("id");
              if (ele.data("frozen") || frozenAccountsRef.current.has(id)) return FROZEN_BORDER_WIDTH;
              return nodeRingMap[id] ? 2 : 1;
            },
            "border-color": (ele: any) => {
              const id = ele.data("id");
              if (ele.data("frozen") || frozenAccountsRef.current.has(id)) return FROZEN_BORDER_COLOR;
              const info = nodeRingMap[id];
              return info ? getRingBorderColor(info.pattern_types) : "#30363d";
            },
          },
        },
        {
          selector: "edge",
          style: {
            width: (ele: any) => Math.max(1, Math.min(4, (ele.data("total_amount") || 0) / 5000)),
            "line-color": "#30363d",
            "target-arrow-color": "#30363d",
            "target-arrow-shape": "triangle",
            "curve-style": "bezier",
            opacity: 0.5,
          },
        },
        {
          selector: ".ring-edge",
          style: { "line-color": "#58a6ff", "target-arrow-color": "#58a6ff", opacity: 0.85, width: 2 },
        },
        {
          selector: "node:selected",
          style: { "border-width": 3, "border-color": "#ffffff", "overlay-opacity": 0.08, "overlay-color": "#ffffff" },
        },
        {
          selector: ".dimmed",
          style: { opacity: 0.06 },
        },
        {
          selector: ".ring-highlighted",
          style: { opacity: 1, "border-width": 3 },
        },
        {
          selector: ".ring-highlighted-edge",
          style: { opacity: 1, width: 2.5 },
        },
        {
          selector: ".frozen-node",
          style: {
            "border-width": FROZEN_BORDER_WIDTH,
            "border-color": FROZEN_BORDER_COLOR,
            "border-style": "solid",
            "border-opacity": 1,
          },
        },
      ],
      layout: {
        name: "cose",
        animate: false,
        nodeDimensionsIncludeLabels: false,
        idealEdgeLength: () => 90,
        nodeRepulsion: () => 12000,
        gravity: 0.25,
        numIter: 1000,
      } as any,
      wheelSensitivity: 0.3,
      minZoom: 0.1,
      maxZoom: 4,
    });

    // Mark ring-internal edges
    cy.edges().forEach((edge) => {
      const src = edge.data("source");
      const tgt = edge.data("target");
      if (nodeRingMap[src] && nodeRingMap[tgt] && nodeRingMap[src].ring_id === nodeRingMap[tgt].ring_id) {
        edge.addClass("ring-edge");
      }
    });

    cy.on("tap", "node", (e) => {
      const node = e.target;
      const ringInfo = nodeRingMap[node.data("id")];
      onSelectAccount({
        account_id: node.data("id"),
        score: node.data("score") || 0,
        ring_id: ringInfo?.ring_id ?? node.data("ring_id") ?? null,
        patterns: node.data("patterns") || [],
      });
    });

    cy.on("tap", (e) => {
      if (e.target === cy) {
        onClearAccount();
        cy.elements().removeClass("dimmed ring-highlighted ring-highlighted-edge");
        cy.nodes().removeStyle("border-width border-color");
        cy.edges().removeStyle("line-color target-arrow-color");
        syncFrozenNodes(cy, frozenAccountsRef.current, showLabelsRef.current);
        (cy.elements() as any).show();
      }
    });

    cyRef.current = cy;

    // Sync any already-frozen accounts & apply initial view mode
    syncFrozenNodes(cy, frozenAccountsRef.current, showLabelsRef.current);
    applyViewMode(cy, "rings", ringNodeIds);

    // Notify parent that graph is ready
    if (onReady) {
      // Double rAF ensures layout + paint are complete
      requestAnimationFrame(() => {
        requestAnimationFrame(() => {
          onReady();
        });
      });
    }

    return () => { cy.destroy(); };
    // Only re-init when actual elements data changes
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [elements]);

  // ── Toggle view mode — hide/show, NO re-init ─────────────────────────
  useEffect(() => {
    const cy = cyRef.current;
    if (!cy) return;
    applyViewMode(cy, viewMode, ringNodeIds);
  }, [viewMode, ringNodeIds]);

  // ── Highlight selected ring & preserve frozen node styling ───────────
  useEffect(() => {
    const cy = cyRef.current;
    if (!cy) return;
    cy.elements().removeClass("dimmed ring-highlighted ring-highlighted-edge");
    cy.nodes().removeStyle("border-width border-color");
    cy.edges().removeStyle("line-color target-arrow-color");

    // Restore visibility for current mode first
    applyViewMode(cy, viewMode, ringNodeIds);

    if (selectedRing) {
      const ring = rings.find((r) => r.ring_id === selectedRing);
      if (ring) {
        const memberSet = new Set(ring.members);
        const borderColor = getRingBorderColor(ring.pattern_types || []);

        cy.elements().filter((e) => !e.hasClass("hidden-node") && !e.hasClass("hidden-edge")).addClass("dimmed");

        cy.nodes().filter((n) => memberSet.has(n.data("id"))).forEach((n) => {
          n.removeClass("dimmed").addClass("ring-highlighted");
          if (!frozenSet.has(n.data("id"))) {
            n.style("border-color", borderColor);
            n.style("border-width", 3);
          }
        });

        cy.edges()
          .filter((e) => memberSet.has(e.data("source")) && memberSet.has(e.data("target")))
          .removeClass("dimmed")
          .addClass("ring-highlighted-edge")
          .style("line-color", borderColor)
          .style("target-arrow-color", borderColor);

        cy.resize();
        const ringNodes = cy.nodes().filter((n) => memberSet.has(n.data("id")));
        if (ringNodes.length > 0) cy.fit(ringNodes, 60);
      }
    }

    syncFrozenNodes(cy, frozenSet, showLabelsRef.current);
  }, [selectedRing, rings, viewMode, ringNodeIds, frozenSet]);

  const fitView = () => cyRef.current?.fit(undefined, 40);

  const resetView = () => {
    const cy = cyRef.current;
    if (!cy) return;
    cy.elements().removeClass("dimmed ring-highlighted ring-highlighted-edge");
    cy.nodes().removeStyle("border-width border-color");
    cy.edges().removeStyle("line-color target-arrow-color");
    syncFrozenNodes(cy, frozenAccountsRef.current, showLabelsRef.current);
    applyViewMode(cy, viewMode, ringNodeIds);
    cy.fit(undefined, 40);
    onClearAccount();
  };

  const toggleLabels = () => {
    const cy = cyRef.current;
    if (!cy) return;
    showLabelsRef.current = !showLabelsRef.current;
    syncFrozenNodes(cy, frozenAccountsRef.current, showLabelsRef.current);
  };

  const handleSetViewMode = (mode: "rings" | "all") => {
    const cy = cyRef.current;
    if (cy) {
      cy.elements().removeClass("dimmed ring-highlighted ring-highlighted-edge");
      cy.nodes().removeStyle("border-width border-color");
      cy.edges().removeStyle("line-color target-arrow-color");
      syncFrozenNodes(cy, frozenAccountsRef.current, showLabelsRef.current);
    }
    onClearAccount();
    setViewMode(mode);
  };

  const noElements = elements.length === 0;
  const visibleNodeCount = viewMode === "rings" ? ringNodeCount : allNodeCount;
  const totalFrozenCount = frozenSet.size;
  const activeRingRisk = activeRing ? getRiskBadge(activeRing.risk_score) : null;
  const activeRingFrozenCount = activeRing
    ? activeRing.members.filter((m) => frozenSet.has(m)).length
    : 0;
  const allActiveRingFrozen =
    !!activeRing && activeRing.members.length > 0 && activeRingFrozenCount === activeRing.members.length;

  return (
    <div className="flex flex-col w-full h-full min-h-[400px] bg-background rounded-lg border border-border overflow-hidden">
      {/* Fraud Ring / Subgraph Detail Header */}
      <div className="shrink-0 flex items-center justify-between gap-3 px-4 py-2.5 border-b border-border bg-card flex-wrap">
        <div className="flex items-center gap-2 flex-wrap min-w-0">
          {activeRing && activeRingRisk ? (
            <>
              <span className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                Subgraph
              </span>
              <span className="text-xs text-muted-foreground">·</span>
              <span className="font-mono text-xs font-semibold text-foreground">{activeRing.ring_id}</span>
              <Badge variant="outline" className={`text-[10px] px-1.5 py-0 font-mono ${activeRingRisk.className}`}>
                {activeRing.risk_score.toFixed(1)} · {activeRingRisk.label}
              </Badge>
              {activeRing.pattern_types?.map((p) => (
                <Badge
                  key={p}
                  variant="outline"
                  className={`text-[10px] px-1.5 py-0 ${
                    patternBadgeStyle[p] || "bg-muted text-muted-foreground border-border"
                  }`}
                >
                  {p}
                </Badge>
              ))}
              <span className="text-[11px] font-mono text-muted-foreground">
                {activeRing.members.length} accounts
              </span>
              {activeRingFrozenCount > 0 && (
                <span className="text-[11px] font-mono text-slate-300">
                  ({activeRingFrozenCount}/{activeRing.members.length} frozen)
                </span>
              )}
            </>
          ) : (
            <>
              <span className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                Fraud Ring Subgraph
              </span>
              {rings.length > 0 && (
                <>
                  <span className="text-xs text-muted-foreground">·</span>
                  <span className="text-[11px] text-muted-foreground">
                    Select a ring to isolate &amp; freeze:
                  </span>
                  {onSelectRing && (
                    <div className="flex items-center gap-1 flex-wrap">
                      {rings.slice(0, 5).map((r) => {
                        const rRisk = getRiskBadge(r.risk_score);
                        return (
                          <button
                            key={r.ring_id}
                            onClick={() => onSelectRing(r.ring_id)}
                            className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-elevated hover:bg-primary/10 border border-border text-[10px] font-mono text-foreground transition-colors"
                          >
                            <span>{r.ring_id}</span>
                            <span className={`px-1 rounded text-[9px] ${rRisk.className}`}>
                              {r.risk_score.toFixed(0)}
                            </span>
                          </button>
                        );
                      })}
                    </div>
                  )}
                </>
              )}
            </>
          )}
        </div>

        <div className="flex items-center gap-2 shrink-0">
          <Badge
            variant="outline"
            className={`text-[11px] px-2 py-0.5 font-mono gap-1 ${
              totalFrozenCount > 0
                ? "bg-slate-800/80 text-slate-200 border-slate-500"
                : "bg-elevated text-muted-foreground border-border"
            }`}
          >
            <Lock className="w-3 h-3" />
            {totalFrozenCount} Frozen
          </Badge>

          {(onFreezeRing || onUnfreezeRing) && (
            <Button
              variant={allActiveRingFrozen ? "outline" : "destructive"}
              size="sm"
              disabled={
                !activeRing ||
                freezingRing ||
                (allActiveRingFrozen ? !onUnfreezeRing : !onFreezeRing)
              }
              onClick={() => {
                if (!activeRing) return;
                if (allActiveRingFrozen) {
                  onUnfreezeRing?.(activeRing.members);
                } else {
                  onFreezeRing?.(activeRing.members);
                }
              }}
              title={
                !activeRing
                  ? "Select a fraud ring first to freeze its accounts"
                  : allActiveRingFrozen
                  ? `Unfreeze all ${activeRing.members.length} accounts in ${activeRing.ring_id}`
                  : `Freeze all ${activeRing.members.length} accounts in ${activeRing.ring_id}`
              }
              className={`h-7 text-xs gap-1.5 ${
                allActiveRingFrozen
                  ? "border-slate-500 text-slate-200 hover:bg-slate-800"
                  : ""
              }`}
            >
              {allActiveRingFrozen ? (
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
      </div>

      {/* Cytoscape Canvas Area */}
      <div className="relative flex-1 min-h-0">
        {/* Toolbar */}
        <div className="absolute top-3 left-3 z-10 flex gap-1.5 flex-wrap">
          <Button variant="outline" size="sm" onClick={fitView} className="text-xs h-7 gap-1">
            <Maximize className="w-3 h-3" /> Fit
          </Button>
          <Button variant="outline" size="sm" onClick={resetView} className="text-xs h-7 gap-1">
            <RotateCcw className="w-3 h-3" /> Reset
          </Button>
          <Button variant="outline" size="sm" onClick={toggleLabels} className="text-xs h-7 gap-1">
            <Tag className="w-3 h-3" /> Labels
          </Button>
          <Button
            variant={viewMode === "rings" ? "default" : "outline"}
            size="sm"
            onClick={() => handleSetViewMode("rings")}
            className="text-xs h-7 gap-1"
          >
            <Focus className="w-3 h-3" /> Rings Only
          </Button>
          <Button
            variant={viewMode === "all" ? "default" : "outline"}
            size="sm"
            onClick={() => handleSetViewMode("all")}
            className="text-xs h-7 gap-1"
          >
            <Network className="w-3 h-3" /> Full Graph
          </Button>
        </div>

        {/* Node count badge */}
        {!noElements && (
          <div className="absolute top-3 right-3 z-10 text-[10px] font-mono text-muted-foreground bg-card/80 border border-border px-2 py-1 rounded">
            {visibleNodeCount} nodes
            {viewMode === "rings" && rings.length > 0 && (
              <span className="ml-1 text-primary">· {rings.length} ring{rings.length !== 1 ? "s" : ""}</span>
            )}
          </div>
        )}

        <div ref={containerRef} className="w-full h-full" />
        <AccountTooltip
          account={selectedAccount}
          onClose={onClearAccount}
          isFrozen={selectedAccount ? frozenSet.has(selectedAccount.account_id) : false}
        />

        {noElements && (
          <div className="absolute inset-0 flex items-center justify-center">
            <span className="text-sm text-muted-foreground">Upload a CSV to visualize the graph</span>
          </div>
        )}

        {!noElements && viewMode === "rings" && ringNodeCount === 0 && (
          <div className="absolute inset-0 flex flex-col items-center justify-center gap-2">
            <Network className="w-8 h-8 text-muted-foreground/40" />
            <span className="text-sm text-muted-foreground">No fraud rings detected</span>
            <button onClick={() => handleSetViewMode("all")} className="text-xs text-primary underline underline-offset-2">
              Show full graph
            </button>
          </div>
        )}
      </div>
    </div>
  );
};

// ── Sync frozen visual state onto Cytoscape nodes ──────────────────────
function syncFrozenNodes(cy: Core, frozenSet: Set<string>, showLabels: boolean) {
  cy.nodes().forEach((n) => {
    const id = n.data("id");
    const isFrozen = frozenSet.has(id);
    n.data("frozen", isFrozen);
    const base = n.data("label") || id;
    n.style("label", showLabels ? (isFrozen ? `🔒 ${base}` : base) : "");

    if (isFrozen) {
      n.addClass("frozen-node");
      n.style("border-width", FROZEN_BORDER_WIDTH);
      n.style("border-color", FROZEN_BORDER_COLOR);
    } else {
      n.removeClass("frozen-node");
      if (!n.hasClass("ring-highlighted")) {
        n.removeStyle("border-width border-color");
      }
    }
  });
  cy.style().update();
}

// ── Pure helper — no re-render triggered ────────────────────────────────
function applyViewMode(cy: Core, mode: "rings" | "all", ringNodeIds: Set<string>) {
  (cy.nodes() as any).show();
  (cy.edges() as any).show();

  if (mode === "rings") {
    // Hide non-ring nodes and their edges instantly
    (cy.nodes().filter((n) => !ringNodeIds.has(n.data("id"))) as any).hide();
    // Hide edges where either endpoint is hidden
    (cy.edges().filter((e) => !ringNodeIds.has(e.data("source")) || !ringNodeIds.has(e.data("target"))) as any).hide();
    // Fit to visible ring nodes only
    const visible = cy.nodes().filter((n) => ringNodeIds.has(n.data("id")));
    if (visible.length > 0) cy.fit(visible, 50);
  } else {
    cy.fit(undefined, 40);
  }
}

export default GraphView;
