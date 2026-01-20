import { useState } from "react";

type BuyerPayload = {
  property_address: string;
  listing_price: number;
  offer_price: number;
  financing_type: "cash" | "conventional" | "fha" | "va" | "usda" | "jumbo" | "other";
  credit_score: number;
  down_payment_percent: number;
  closing_days: number;
  contingencies: string[];
  earnest_money: number;
  loan_preapproval: boolean;
  escalation_clause: boolean;
};

type OfferResponse = {
  overall_score: number;
  strength_classification: string;
  score_breakdown: Record<string, number>;
  risk_flags: string[];
  recommended_range?: { lower: number; upper: number; rationale: string };
  ai_summary: string;
};

export function BuyerStrengthWidget() {
  const [offer, setOffer] = useState<BuyerPayload>({
    property_address: "123 Main St, Austin, TX",
    listing_price: 300000,
    offer_price: 295000,
    financing_type: "conventional",
    credit_score: 740,
    down_payment_percent: 20,
    closing_days: 25,
    contingencies: [],
    earnest_money: 5000,
    loan_preapproval: true,
    escalation_clause: false,
  });
  const [result, setResult] = useState<OfferResponse | null>(null);
  const [loading, setLoading] = useState(false);

  async function handleSubmit() {
    setLoading(true);
    const res = await fetch("/api/v1/buyer/score", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(offer),
    });
    setResult(await res.json());
    setLoading(false);
  }

  return (
    <section className="space-y-4 rounded-md border p-4 shadow">
      <header>
        <h2 className="text-lg font-semibold">Offer Strength</h2>
        <p className="text-sm text-slate-500">
          Rule-based score + GPT guidance without exposing private data.
        </p>
      </header>

      <button
        className="rounded bg-blue-600 px-3 py-1 text-white disabled:opacity-50"
        onClick={handleSubmit}
        disabled={loading}
      >
        {loading ? "Scoring..." : "Score Offer"}
      </button>

      {result && (
        <div className="rounded bg-slate-50 p-3">
          <p className="text-sm uppercase text-slate-500">{result.strength_classification}</p>
          <p className="text-3xl font-bold">{result.overall_score.toFixed(1)}%</p>
          <p className="text-sm text-slate-600">{result.ai_summary}</p>
          {result.recommended_range && (
            <p className="text-xs text-slate-500">
              Suggested range: ${result.recommended_range.lower.toLocaleString()} – $
              {result.recommended_range.upper.toLocaleString()}
            </p>
          )}
          <ul className="mt-2 list-disc pl-5 text-sm text-red-600">
            {result.risk_flags.map((flag) => (
              <li key={flag}>{flag}</li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}
