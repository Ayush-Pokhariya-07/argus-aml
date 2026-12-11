import { Shield, Download, UploadCloud, Lock } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";

interface HeaderBarProps {
  apiOnline: boolean;
  result: any;
  onNewAnalysis?: () => void;
  frozenCount?: number;
}

const HeaderBar = ({ apiOnline, result, onNewAnalysis, frozenCount }: HeaderBarProps) => {
  const handleExport = () => {
    if (!result) return;
    
    // Export in the exact format with accounts, suspicious_accounts, fraud_rings, summary
    const exportData = {
      accounts: result.allAccounts || [],
      suspicious_accounts: result.suspicious_accounts || [],
      fraud_rings: result.fraud_rings || [],
      summary: {
        total_accounts_analyzed: result.summary?.total_accounts || 0,
        suspicious_accounts_flagged: result.summary?.suspicious_count || 0,
        fraud_rings_detected: result.summary?.ring_count || 0,
        processing_time_seconds: result.summary?.processing_time || 0,
      },
    };
    
    const blob = new Blob([JSON.stringify(exportData, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `argus-analysis-${Date.now()}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <header className="flex items-center justify-between px-5 py-3 border-b border-border bg-card">
      <div className="flex items-center gap-3">
        <Shield className="w-5 h-5 text-primary" />
        <div className="flex flex-col">
          <span className="text-sm font-semibold tracking-wide text-foreground">
            ARGUS — Graph-Native AML Intelligence Platform
          </span>
          <span className="text-[11px] text-muted-foreground tracking-wide">
            Hybrid C++20 Graph Topology &amp; XGBoost Risk Scoring Engine
          </span>
        </div>
      </div>
      <div className="flex items-center gap-3">
        {typeof frozenCount === "number" && (
          <Badge
            variant="outline"
            className={`text-xs gap-1.5 font-mono ${
              frozenCount > 0
                ? "bg-slate-800/80 text-slate-200 border-slate-500"
                : "bg-card text-muted-foreground border-border"
            }`}
          >
            <Lock className="w-3 h-3" />
            {frozenCount} Frozen
          </Badge>
        )}
        <div className="flex items-center gap-2 text-xs">
          <span
            className={`w-2 h-2 rounded-full ${
              apiOnline ? "bg-risk-low" : "bg-risk-critical"
            }`}
          />
          <span className="text-muted-foreground">
            API {apiOnline ? "Online" : "Offline"}
          </span>
        </div>
        {onNewAnalysis && (
          <Button
            variant="outline"
            size="sm"
            onClick={onNewAnalysis}
            className="text-xs gap-1.5"
          >
            <UploadCloud className="w-3.5 h-3.5" />
            New Analysis
          </Button>
        )}
        <Button
          variant="outline"
          size="sm"
          onClick={handleExport}
          disabled={!result}
          className="text-xs gap-1.5"
        >
          <Download className="w-3.5 h-3.5" />
          Export JSON
        </Button>
      </div>
    </header>
  );
};

export default HeaderBar;
