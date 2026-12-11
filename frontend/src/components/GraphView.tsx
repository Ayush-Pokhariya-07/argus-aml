import { useEffect, useRef, useState, useMemo } from "react";
import cytoscape, { Core } from "cytoscape";
import { Button } from "@/components/ui/button";
import { Maximize, RotateCcw, Tag, Network, Focus } from "lucide-react";
import AccountTooltip from "./AccountTooltip";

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

const GraphView = ({ elements, rings, selectedRing, selectedAccount, onSelectAccount, onClearAccount, onReady }: GraphViewProps) => {
  const containerRef = useRef<HTMLDivElement>(null);
  const cyRef = useRef<Core | null>(null);
  const showLabelsRef = useRef(true);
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
            label: (ele: any) => showLabelsRef.current ? (ele.data("label") || ele.data("id")) : "",
            "font-size": "9px",
            color: "#e6edf3",
            "text-valign": "bottom",
            "text-margin-y": 6,
            "text-outline-width": 2,
            "text-outline-color": "#0d1117",
            "border-width": (ele: any) => nodeRingMap[ele.data("id")] ? 2 : 1,
            "border-color": (ele: any) => {
              const info = nodeRingMap[ele.data("id")];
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
        (cy.elements() as any).show();
      }
    });

    cyRef.current = cy;

    // Apply initial view mode (rings only by default)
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

  // ── Highlight selected ring ──────────────────────────────────────────
  useEffect(() => {
    const cy = cyRef.current;
    if (!cy) return;
    cy.elements().removeClass("dimmed ring-highlighted ring-highlighted-edge");

    // Restore visibility for current mode first
    applyViewMode(cy, viewMode, ringNodeIds);

    if (selectedRing) {
      const ring = rings.find((r) => r.ring_id === selectedRing);
      if (!ring) return;
      const memberSet = new Set(ring.members);
      const borderColor = getRingBorderColor(ring.pattern_types || []);

      cy.elements().filter((e) => !e.hasClass("hidden-node") && !e.hasClass("hidden-edge")).addClass("dimmed");

      cy.nodes().filter((n) => memberSet.has(n.data("id"))).forEach((n) => {
        n.removeClass("dimmed").addClass("ring-highlighted");
        n.style("border-color", borderColor);
        n.style("border-width", 3);
      });

      cy.edges()
        .filter((e) => memberSet.has(e.data("source")) && memberSet.has(e.data("target")))
        .removeClass("dimmed")
        .addClass("ring-highlighted-edge")
        .style("line-color", borderColor)
        .style("target-arrow-color", borderColor);

      const ringNodes = cy.nodes().filter((n) => memberSet.has(n.data("id")));
      if (ringNodes.length > 0) cy.fit(ringNodes, 60);
    }
  }, [selectedRing, rings, viewMode, ringNodeIds]);

  const fitView = () => cyRef.current?.fit(undefined, 40);

  const resetView = () => {
    const cy = cyRef.current;
    if (!cy) return;
    cy.elements().removeClass("dimmed ring-highlighted ring-highlighted-edge");
    applyViewMode(cy, viewMode, ringNodeIds);
    cy.fit(undefined, 40);
    onClearAccount();
  };

  const toggleLabels = () => {
    const cy = cyRef.current;
    if (!cy) return;
    showLabelsRef.current = !showLabelsRef.current;
    cy.nodes().forEach((n) => {
      n.style("label", showLabelsRef.current ? (n.data("label") || n.data("id")) : "");
    });
  };

  const handleSetViewMode = (mode: "rings" | "all") => {
    // Clear highlights when switching
    const cy = cyRef.current;
    if (cy) cy.elements().removeClass("dimmed ring-highlighted ring-highlighted-edge");
    onClearAccount();
    setViewMode(mode);
  };

  const noElements = elements.length === 0;
  const visibleNodeCount = viewMode === "rings" ? ringNodeCount : allNodeCount;

  return (
    <div className="relative w-full h-full min-h-[400px] bg-background rounded-lg border border-border overflow-hidden">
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
      <AccountTooltip account={selectedAccount} onClose={onClearAccount} />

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
  );
};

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
