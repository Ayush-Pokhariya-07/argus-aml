export interface RiskBadgeInfo {
  label: string;
  className: string;
  barColor: string;
}

/**
 * Returns color-coded risk badge styling:
 * - Red for score > 80
 * - Yellow/Amber for score 50–80
 * - Emerald/Green for score < 50
 */
export function getRiskBadge(score: number): RiskBadgeInfo {
  if (score > 80) {
    return {
      label: "CRITICAL",
      className: "bg-red-500/20 text-red-400 border-red-500/40",
      barColor: "hsl(2, 93%, 63%)",
    };
  }
  if (score >= 50) {
    return {
      label: "HIGH",
      className: "bg-amber-500/20 text-amber-400 border-amber-500/40",
      barColor: "hsl(44, 74%, 57%)",
    };
  }
  return {
    label: "LOW",
    className: "bg-emerald-500/20 text-emerald-400 border-emerald-500/40",
    barColor: "hsl(131, 50%, 48%)",
  };
}
