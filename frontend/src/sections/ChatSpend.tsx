import type { BudgetStatus } from "../api/chat";
import { formatTime } from "./formatTime";

/** A month at 80% of the cap or more. */
type NearCap = BudgetStatus & { state: Exclude<BudgetStatus["state"], "normal"> };

function isNearCap(budget: BudgetStatus): budget is NearCap {
  return budget.state !== "normal";
}

/** What the line adds to the figures, so colour is never the only sign. */
function stateNote({ state, percent_used }: NearCap): string {
  switch (state) {
    case "warning":
      return ` Close to the cap: ${percent_used}% used.`;
    case "degraded":
      return " Cap reached: replies are shorter.";
    case "stopped":
      return " Cap reached: MILES is paused until next month.";
  }
}

/** The API's strings: spend to the cent, the cap without a pointless ".00". */
function money(spend: string, cap: string): string {
  return `NZ$${Number(spend).toFixed(2)} of NZ$${Number(cap).toFixed(2).replace(/\.00$/, "")}`;
}

/** The month's Claude spend against the cap, with a thin meter. Nothing until 80% of it. */
export default function ChatSpend({ budget, readAt }: { budget: BudgetStatus; readAt: string }) {
  if (!isNearCap(budget)) {
    return null;
  }
  const figures = `${money(budget.spend_nzd, budget.cap_nzd)} this month (estimated)`;
  const note = stateNote(budget);
  const text = `${figures}.${note}`;
  const used = Math.min(budget.percent_used, 100);

  return (
    <div className="spend" data-state={budget.state}>
      <p className="spend-text">
        {text} <span className="spend-updated">updated {formatTime(readAt)}</span>
      </p>
      <div
        role="meter"
        className="spend-meter"
        aria-label="Claude spend this month"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={used}
        aria-valuetext={text}
      >
        <div className="spend-used" style={{ width: `${used}%` }} />
      </div>
    </div>
  );
}
