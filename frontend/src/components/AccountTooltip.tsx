import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { motion, AnimatePresence } from "framer-motion";
import { X } from "lucide-react";

interface AccountData {
  account_id: string;
  score: number;
  ring_id?: string;
  patterns?: string[];
}

interface AccountTooltipProps {
  account: AccountData | null;
  onClose: () => void;
}

const getTierInfo = (score: number) => {
  if (score >= 80) return { label: "CRITICAL", className: "bg-risk-critical/20 text-risk-critical border-risk-critical/30" };
  if (score >= 60) return { label: "HIGH", className: "bg-risk-high/20 text-risk-high border-risk-high/30" };
  if (score >= 40) return { label: "MEDIUM", className: "bg-risk-medium/20 text-risk-medium border-risk-medium/30" };
  return { label: "LOW", className: "bg-risk-low/20 text-risk-low border-risk-low/30" };
};

const AccountTooltip = ({ account, onClose }: AccountTooltipProps) => {
  if (!account) return null;
  const tier = getTierInfo(account.score);

  return (
    <AnimatePresence>
      <motion.div
        initial={{ opacity: 0, y: 10 }}
        animate={{ opacity: 1, y: 0 }}
        exit={{ opacity: 0, y: 10 }}
        className="absolute bottom-4 right-4 z-10 w-72"
      >
        <Card className="bg-elevated border-border p-4 shadow-lg">
          <div className="flex items-start justify-between mb-3">
            <span className="font-mono text-sm font-semibold text-foreground">{account.account_id}</span>
            <button onClick={onClose} className="text-muted-foreground hover:text-foreground">
              <X className="w-3.5 h-3.5" />
            </button>
          </div>
          <div className="space-y-2 text-xs">
            <div className="flex justify-between items-center">
              <span className="text-muted-foreground">Score</span>
              <span className="font-mono font-semibold text-foreground">{account.score.toFixed(1)}</span>
            </div>
            <div className="flex justify-between items-center">
              <span className="text-muted-foreground">Tier</span>
              <Badge variant="outline" className={tier.className}>{tier.label}</Badge>
            </div>
            {account.ring_id && (
              <div className="flex justify-between items-center">
                <span className="text-muted-foreground">Ring</span>
                <span className="font-mono text-primary">{account.ring_id}</span>
              </div>
            )}
            {account.patterns && account.patterns.length > 0 && (
              <div className="pt-2 border-t border-border">
                <span className="text-muted-foreground block mb-1.5">Patterns</span>
                <div className="space-y-1">
                  {account.patterns.map((p) => (
                    <div key={p} className="font-mono text-foreground">• {p}</div>
                  ))}
                </div>
              </div>
            )}
          </div>
        </Card>
      </motion.div>
    </AnimatePresence>
  );
};

export default AccountTooltip;
