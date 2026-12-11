import { Users, AlertTriangle, GitBranch, Clock, Cpu } from "lucide-react";
import { Card } from "@/components/ui/card";
import { motion } from "framer-motion";

interface CppEngineTelemetry {
  latency_ms?: number;
  cycles_found?: number;
  cycle_accounts_count?: number;
  smurf_accounts_count?: number;
}

interface SummaryData {
  total_accounts?: number;
  suspicious_count?: number;
  ring_count?: number;
  processing_time?: number;
  cpp_engine?: CppEngineTelemetry;
}

interface SummaryCardsProps {
  summary: SummaryData | null;
}

const metrics = [
  { key: "total_accounts" as const, label: "Accounts Analysed", icon: Users },
  { key: "suspicious_count" as const, label: "Suspicious Flagged", icon: AlertTriangle },
  { key: "ring_count" as const, label: "Fraud Rings", icon: GitBranch },
  { key: "processing_time" as const, label: "Processing Time", icon: Clock },
  { key: "cpp_latency" as const, label: "C++20 Engine Latency", icon: Cpu },
];

const SummaryCards = ({ summary }: SummaryCardsProps) => {
  const formatValue = (key: (typeof metrics)[number]["key"]) => {
    if (!summary) return "—";
    if (key === "cpp_latency") {
      const ms = summary.cpp_engine?.latency_ms;
      return ms === undefined ? "—" : `${ms.toFixed(3)} ms`;
    }
    const value = summary[key];
    if (value === undefined) return "—";
    if (key === "processing_time") return `${value.toFixed(2)}s`;
    return value.toLocaleString();
  };

  return (
    <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-5 gap-3">
      {metrics.map((m, i) => (
        <motion.div
          key={m.key}
          initial={{ opacity: 0, y: 8 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: i * 0.05, duration: 0.3 }}
        >
          <Card className="bg-card border-border p-4 hover:border-primary/30 transition-colors">
            <div className="flex items-center gap-2 mb-2">
              <m.icon className="w-3.5 h-3.5 text-muted-foreground" />
              <span className="text-xs text-muted-foreground uppercase tracking-wider">{m.label}</span>
            </div>
            <div className="text-xl font-mono font-semibold text-foreground">
              {formatValue(m.key)}
            </div>
          </Card>
        </motion.div>
      ))}
    </div>
  );
};

export default SummaryCards;
