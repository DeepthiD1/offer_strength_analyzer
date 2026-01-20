type SellerOffer = {
  offer_id: string;
  buyer_name?: string;
  offer_price: number;
  financing_type: string;
  credit_score: number;
  down_payment_percent: number;
  closing_days: number;
  contingencies: string[];
  earnest_money: number;
  loan_preapproval: boolean;
  escalation_clause: boolean;
};

type SellerResponse = {
  ranked_offers: Array<{
    offer_id: string;
    buyer_name?: string;
    overall_score: number;
    strength_classification: string;
    score_breakdown: Record<string, number>;
    risk_flags: string[];
  }>;
  ai_summary: string;
  best_offer_recommendation: {
    offer_id: string;
    buyer_name?: string;
    summary: string;
  };
};

export async function fetchSellerComparison(
  propertyAddress: string,
  listingPrice: number,
  offers: SellerOffer[]
): Promise<SellerResponse> {
  const res = await fetch("/api/v1/seller/compare", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ property_address: propertyAddress, listing_price: listingPrice, offers }),
  });

  if (!res.ok) {
    throw new Error(`Comparison failed: ${res.statusText}`);
  }

  return res.json();
}
