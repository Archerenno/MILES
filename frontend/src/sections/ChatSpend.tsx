import type { BudgetStatus } from "../api/chat";

/** What the line adds from 80% of the cap on, so colour is never the only sign. */
function stateNote({ state, percent_used }: BudgetStatus): string {
  switch (state) {
    case "normal":
      return "";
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

/** The month's Claude spend against the cap, with a thin meter. */
export default function ChatSpend({ budget }: { budget: BudgetStatus }) {
  const figures = `${money(budget.spend_nzd, budget.cap_nzd)} this month (estimated)`;
  const note = stateNote(budget);
  const text = note ? `${figures}.${note}` : figures;
  const used = Math.min(budget.percent_used, 100);

  return (
    <div className="spend" data-state={budget.state}>
      <p className="spend-text">{text}</p>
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
