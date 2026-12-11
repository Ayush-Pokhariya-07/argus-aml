import { useState, useEffect, useCallback, useRef } from "react";
import axios from "axios";
import { Shield, AlertCircle } from "lucide-react";
import { toast } from "sonner";
import HeaderBar from "@/components/HeaderBar";
import Upload from "@/components/Upload";
import SummaryCards from "@/components/SummaryCards";
import GraphView from "@/components/GraphView";
import RingTable from "@/components/RingTable";
import SuspiciousAccounts from "@/components/SuspiciousAccounts";
import RingSidebar from "@/components/RingSidebar";

// Use environment variable for API URL, fallback to localhost for development
const API_BASE = import.meta.env.VITE_API_URL || "http://localhost:8000";

type View = "upload" | "loading" | "dashboard";

const ANALYSIS_STEPS = [
  "Building transaction graph",
  "Detecting cycle rings",
  "Detecting smurfing patterns",
  "Detecting shell networks",
  "Scoring accounts",
  "Consolidating fraud communities",
];

const Index = () => {
  const [view, setView] = useState<View>("upload");
  const [result, setResult] = useState<any>(null);
  const [fileName, setFileName] = useState("");
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [selectedRing, setSelectedRing] = useState<string | null>(null);
  const [selectedAccount, setSelectedAccount] = useState<any>(null);
  const [apiOnline, setApiOnline] = useState(false);
  const [activeStep, setActiveStep] = useState(0);
  const [dashboardReady, setDashboardReady] = useState(false);
  const [frozenAccounts, setFrozenAccounts] = useState<Set<string>>(new Set());
  const [freezingRing, setFreezingRing] = useState(false);
  const dashboardTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  // Health polling & sync initial frozen accounts
  useEffect(() => {
    const check = async () => {
      try {
        const res = await axios.get(`${API_BASE}/health`, { timeout: 3000 });
        const online = res.data?.status === "ok";
        setApiOnline(online);
        if (online) {
          try {
            const frozenRes = await axios.get(`${API_BASE}/api/v1/accounts/frozen`, { timeout: 3000 });
            const list = Array.isArray(frozenRes.data)
              ? frozenRes.data
              : (frozenRes.data?.frozen_accounts ?? []);
            setFrozenAccounts(new Set(list));
          } catch {
            // Non-fatal if frozen endpoint is temporarily unavailable
          }
        }
      } catch {
        setApiOnline(false);
      }
    };
    check();
    const interval = setInterval(check, 30000);
    return () => clearInterval(interval);
  }, []);

  // Step animation timer — only runs when view is "loading"
  // Stops at second-to-last step; the final step stays "in progress" until data arrives
  useEffect(() => {
    if (view !== "loading") {
      setActiveStep(0);
      return;
    }
    const maxAutoStep = ANALYSIS_STEPS.length - 2; // stop before last step
    const timer = setInterval(() => {
      setActiveStep((prev) => (prev < maxAutoStep ? prev + 1 : prev));
    }, 900);
    return () => clearInterval(timer);
  }, [view]);

  const handleUpload = useCallback(async (file: File) => {
    // 1. Immediately switch to loading view
    setUploadError(null);
    setSelectedRing(null);
    setSelectedAccount(null);
    setResult(null);
    setFileName(file.name);
    setView("loading");

    const startTime = Date.now();
    const MIN_LOADING_MS = 1800; // minimum time to show loader

    try {
      const formData = new FormData();
      formData.append("file", file);
      const res = await axios.post(`${API_BASE}/graph-data`, formData, {
        headers: { "Content-Type": "multipart/form-data" },
        timeout: 120000,
      });
      const raw = res.data;

      // ── Normalize backend → frontend field names ─────────────────
      const allAccounts = (raw.accounts || []).map((a: any) => ({
        account_id: a.account_id,
        suspicion_score: a.suspicion_score ?? a.score ?? 0,
        detected_patterns: a.detected_patterns ?? a.patterns ?? [],
        ring_id: a.ring_id ?? null,
      }));

      const accounts = (raw.suspicious_accounts || []).map((a: any) => ({
        account_id: a.account_id,
        score: a.suspicion_score ?? a.score ?? 0,
        ring_id: a.ring_id ?? null,
        patterns: a.detected_patterns ?? a.patterns ?? [],
      }));

      const rings = (raw.fraud_rings || []).map((r: any) => ({
        ring_id: r.ring_id,
        risk_score: r.risk_score ?? 0,
        members: r.member_accounts ?? r.members ?? [],
        pattern_types: r.pattern_type
          ? r.pattern_type.split("+")
          : (r.pattern_types ?? []),
      }));

      const s = raw.summary || {};
      const summary = {
        total_accounts:   s.total_accounts_analyzed  ?? s.total_accounts  ?? 0,
        suspicious_count: s.suspicious_accounts_flagged ?? s.suspicious_count ?? 0,
        ring_count:       s.fraud_rings_detected       ?? s.ring_count       ?? 0,
        processing_time:  s.processing_time_seconds    ?? s.processing_time  ?? 0,
        cpp_engine: s.cpp_engine
          ? {
              latency_ms: s.cpp_engine.latency_ms ?? 0,
              cycles_found: s.cpp_engine.cycles_found ?? 0,
              cycle_accounts_count: s.cpp_engine.cycle_accounts_count ?? 0,
              smurf_accounts_count: s.cpp_engine.smurf_accounts_count ?? 0,
            }
          : undefined,
      };

      const elements = (raw.elements || []).map((el: any) => {
        if (el.data?.suspicion_score !== undefined) {
          return { ...el, data: { ...el.data, score: el.data.suspicion_score } };
        }
        return el;
      });

      // 2. Data ready — flash all steps to "complete", wait minimum time, then show dashboard
      const elapsed = Date.now() - startTime;
      const remaining = Math.max(0, MIN_LOADING_MS - elapsed);

      // Mark all steps as done
      setActiveStep(ANALYSIS_STEPS.length);

      // Wait remaining minimum time so user sees the completed steps
      await new Promise((r) => setTimeout(r, remaining + 400));

      setDashboardReady(false);
      setResult({
        accounts,
        allAccounts,
        rings,
        elements,
        summary,
        suspicious_accounts: raw.suspicious_accounts || [],
        fraud_rings: raw.fraud_rings || [],
      });
      setView("dashboard");
    } catch (err: any) {
      const msg =
        err?.response?.data?.detail ||
        err?.message ||
        "Analysis failed. Check that the backend is running on port 8000.";
      setUploadError(msg);
      // Go back to upload screen on error
      setView("upload");
    }
  }, []);

  const handleNewAnalysis = useCallback(() => {
    setResult(null);
    setUploadError(null);
    setSelectedRing(null);
    setSelectedAccount(null);
    setDashboardReady(false);
    setView("upload");
  }, []);

  const updateFreezeStatus = useCallback(
    async (action: "freeze" | "unfreeze", accountIds: string[]) => {
      if (!accountIds || accountIds.length === 0) return;
      setFreezingRing(true);
      try {
        const res = await axios.post(`${API_BASE}/api/v1/accounts/${action}`, {
          account_ids: accountIds,
        });
        const returnedList: string[] | undefined = res.data?.frozen_accounts;
        if (Array.isArray(returnedList)) {
          setFrozenAccounts(new Set(returnedList));
          toast.success(
            action === "freeze"
              ? `Froze ${accountIds.length} ring account(s) — ${res.data?.frozen_count ?? returnedList.length} total frozen`
              : `Unfroze ${accountIds.length} ring account(s) — ${res.data?.frozen_count ?? returnedList.length} total frozen`
          );
        } else {
          setFrozenAccounts((prev) => {
            const next = new Set(prev);
            for (const id of accountIds) {
              if (action === "freeze") next.add(id);
              else next.delete(id);
            }
            return next;
          });
          toast.success(
            action === "freeze"
              ? `Froze ${accountIds.length} ring account(s)`
              : `Unfroze ${accountIds.length} ring account(s)`
          );
        }
      } catch (err: any) {
        const msg =
          err?.response?.data?.detail ||
          err?.message ||
          `Failed to ${action} ring accounts.`;
        toast.error(msg);
      } finally {
        setFreezingRing(false);
      }
    },
    []
  );

  const handleFreezeRing = useCallback(
    (accountIds: string[]) => updateFreezeStatus("freeze", accountIds),
    [updateFreezeStatus]
  );

  const handleUnfreezeRing = useCallback(
    (accountIds: string[]) => updateFreezeStatus("unfreeze", accountIds),
    [updateFreezeStatus]
  );

  // Called by GraphView when Cytoscape finishes initializing
  const handleGraphReady = useCallback(() => {
    // Small delay to let the full DOM paint before removing overlay
    if (dashboardTimerRef.current) clearTimeout(dashboardTimerRef.current);
    dashboardTimerRef.current = setTimeout(() => {
      setDashboardReady(true);
    }, 300);
  }, []);

  // Safety-net: always remove overlay after max 3 seconds even if onReady doesn't fire
  useEffect(() => {
    if (view !== "dashboard" || dashboardReady) return;
    const fallback = setTimeout(() => setDashboardReady(true), 3000);
    return () => clearTimeout(fallback);
  }, [view, dashboardReady]);

  // =====================================================================
  //  LOADING SCREEN
  // =====================================================================
  if (view === "loading") {
    return (
      <div className="flex flex-col items-center justify-center min-h-screen bg-background gap-8 px-4">
        {/* Spinner — pure inline styles, no CSS class dependency */}
        <div className="relative flex items-center justify-center" style={{ width: 80, height: 80 }}>
          <div
            style={{
              width: 64,
              height: 64,
              border: '3px solid hsl(212 100% 67% / 0.2)',
              borderTopColor: 'hsl(212 100% 67%)',
              borderRadius: '50%',
              animation: 'argus-spinner 0.8s linear infinite',
            }}
          />
          <Shield className="absolute w-6 h-6 text-primary" />
        </div>

        <div className="text-center space-y-1">
          <p className="text-sm font-medium text-foreground">
            {activeStep >= ANALYSIS_STEPS.length
              ? "Analysis complete — loading dashboard…"
              : "Analysing transactions…"}
          </p>
          <p className="text-xs text-muted-foreground font-mono">
            {fileName}
          </p>
        </div>

        {/* Step list */}
        <div className="space-y-2.5 w-full max-w-xs">
          {ANALYSIS_STEPS.map((step, i) => {
            const done = i < activeStep;
            const current = i === activeStep;
            return (
              <div
                key={step}
                className={`flex items-center gap-2.5 text-xs transition-colors duration-300 ${
                  done
                    ? "text-primary"
                    : current
                    ? "text-foreground font-medium"
                    : "text-muted-foreground/50"
                }`}
              >
                <span
                  className={`w-2 h-2 rounded-full shrink-0 transition-colors duration-300 ${
                    done
                      ? "bg-primary"
                      : current
                      ? "bg-primary animate-pulse"
                      : "bg-muted-foreground/30"
                  }`}
                />
                {step}
              </div>
            );
          })}
        </div>
      </div>
    );
  }

  // =====================================================================
  //  UPLOAD SCREEN
  // =====================================================================
  if (view === "upload") {
    return (
      <div className="flex flex-col items-center justify-center min-h-screen bg-background px-4 gap-6">
        {/* Branding */}
        <div className="text-center space-y-3">
          <div className="flex items-center justify-center">
            <div className="p-3 rounded-xl bg-primary/10 border border-primary/20">
              <Shield className="w-7 h-7 text-primary" />
            </div>
          </div>
          <h1 className="text-2xl font-bold tracking-tight text-foreground">
            ARGUS — Graph-Native AML Intelligence Platform
          </h1>
          <p className="text-sm font-medium text-primary/90 max-w-lg mx-auto">
            Hybrid C++20 Graph Topology &amp; XGBoost Risk Scoring Engine
          </p>
          <p className="text-xs text-muted-foreground max-w-md mx-auto leading-relaxed">
            Upload a transaction CSV to detect fraud rings, smurfing, and layered shell networks.
          </p>
        </div>

        {/* API Status */}
        <div className="flex items-center justify-center gap-2 text-xs">
          <span
            className={`w-2 h-2 rounded-full ${
              apiOnline ? "bg-risk-low" : "bg-risk-critical"
            }`}
          />
          <span className="text-muted-foreground">
            API {apiOnline ? "Online" : "Offline — start the backend on port 8000"}
          </span>
        </div>

        {/* Upload card */}
        <div className="space-y-3 w-full max-w-lg">
          <Upload onUpload={handleUpload} loading={false} fullscreen />

          {uploadError && (
            <div className="flex items-start gap-2 px-4 py-3 rounded-lg bg-risk-critical/10 border border-risk-critical/30 text-xs text-risk-critical">
              <AlertCircle className="w-4 h-4 mt-0.5 shrink-0" />
              <span>{uploadError}</span>
            </div>
          )}
        </div>

        {/* Feature pills */}
        <div className="flex flex-wrap justify-center gap-2">
          {["Cycle Detection", "Smurfing / Fan-out", "Layered Shell Networks", "Graph Scoring"].map(
            (f) => (
              <span
                key={f}
                className="text-xs px-3 py-1 rounded-full bg-card border border-border text-muted-foreground"
              >
                {f}
              </span>
            )
          )}
        </div>
      </div>
    );
  }

  // =====================================================================
  //  DASHBOARD SCREEN
  // =====================================================================
  const rings = result?.rings || [];
  const accounts = result?.accounts || [];
  const elements = result?.elements || [];
  const summary = result?.summary || null;

  return (
    <div className="relative flex flex-col h-screen bg-background overflow-hidden">
      {/* Blur overlay while dashboard components mount */}
      {!dashboardReady && (
        <div className="absolute inset-0 z-50 flex flex-col items-center justify-center bg-background/80 backdrop-blur-sm">
          <div
            style={{
              width: 40,
              height: 40,
              border: '3px solid hsl(212 100% 67% / 0.2)',
              borderTopColor: 'hsl(212 100% 67%)',
              borderRadius: '50%',
              animation: 'argus-spinner 0.8s linear infinite',
            }}
          />
          <p className="mt-3 text-sm text-muted-foreground">Rendering dashboard…</p>
        </div>
      )}
      <HeaderBar
        apiOnline={apiOnline}
        result={result}
        onNewAnalysis={handleNewAnalysis}
        frozenCount={frozenAccounts.size}
      />

      <div className="flex flex-1 overflow-hidden">
        {/* Sidebar */}
        <aside className="w-64 shrink-0 border-r border-border bg-card p-4 overflow-y-auto scrollbar-thin hidden lg:block">
          <div className="space-y-6">
            <RingSidebar
              rings={rings}
              selectedRing={selectedRing}
              onSelectRing={setSelectedRing}
              frozenAccounts={frozenAccounts}
            />
            {/* Score Legend */}
            <div className="space-y-2">
              <h3 className="text-xs text-muted-foreground uppercase tracking-wider px-1">
                Risk Tiers
              </h3>
              <div className="space-y-1.5 text-xs px-1">
                {[
                  { color: "bg-red-500", label: "Critical (> 80)" },
                  { color: "bg-amber-400", label: "High (50–80)" },
                  { color: "bg-emerald-500", label: "Low (< 50)" },
                  { color: "bg-slate-600 ring-1 ring-slate-400/50", label: "🔒 Frozen Account" },
                ].map((tier) => (
                  <div key={tier.label} className="flex items-center gap-2">
                    <span className={`w-2.5 h-2.5 rounded-full ${tier.color}`} />
                    <span className="text-muted-foreground">{tier.label}</span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </aside>

        {/* Main Content */}
        <main className="flex-1 overflow-y-auto scrollbar-thin p-4 space-y-4">
          <SummaryCards summary={summary} />

          {/* Graph */}
          <div className="h-[480px] lg:h-[530px]">
            <GraphView
              elements={elements}
              rings={rings}
              selectedRing={selectedRing}
              selectedAccount={selectedAccount}
              onSelectAccount={setSelectedAccount}
              onClearAccount={() => setSelectedAccount(null)}
              onReady={handleGraphReady}
              frozenAccounts={frozenAccounts}
              onFreezeRing={handleFreezeRing}
              onUnfreezeRing={handleUnfreezeRing}
              freezingRing={freezingRing}
              onSelectRing={setSelectedRing}
            />
          </div>

          <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
            <RingTable
              rings={rings}
              selectedRing={selectedRing}
              onSelectRing={setSelectedRing}
              frozenAccounts={frozenAccounts}
              onFreezeRing={handleFreezeRing}
              onUnfreezeRing={handleUnfreezeRing}
              freezingRing={freezingRing}
            />
            <SuspiciousAccounts
              accounts={accounts}
              selectedRing={selectedRing}
              onSelectAccount={setSelectedAccount}
              frozenAccounts={frozenAccounts}
            />
          </div>
        </main>
      </div>
    </div>
  );
};

export default Index;
