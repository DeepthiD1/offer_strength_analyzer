const { useState } = React;

type ListingSnapshot = {
  list_price?: number | null;
  status?: string | null;
  beds?: number | null;
  baths?: number | null;
  sqft?: number | null;
  hoa_fee?: number | null;
  property_tax?: number | null;
  days_on_market?: number | null;
};

type ListingVerification = {
  reapi_listing: ListingSnapshot;
  user_reference_listing?: ListingSnapshot | null;
  source_label: string;
  confidence_notes: string[];
  missing_fields: string[];
};

type ListingLookupResponse = {
  listing_verification: ListingVerification;
};

type BuyerPayload = {
  property_id: string;
  listing_url: string;
  property_address: string;
  listing_price: number;
  offer_price: number;
  financing_type: string;
  credit_score: number;
  down_payment_percent: number;
  closing_days: number;
  contingencies: string[];
  earnest_money: number;
  loan_preapproval: boolean;
  escalation_clause: boolean;
  user_reference_listing?: ListingSnapshot;
};

type BuyerResponse = {
  overall_score: number;
  strength_classification: string;
  score_breakdown: Record<string, number>;
  risk_flags: string[];
  ai_summary: string;
  negotiation_suggestions: Array<{ text: string; projected_score?: number | null }>;
  recommended_range?: { lower: number; upper: number; rationale: string } | null;
  listing_verification: ListingVerification;
};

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
    risk_flags: string[];
  }>;
  ai_summary: string;
  best_offer_recommendation: {
    offer_id: string;
    buyer_name?: string;
    summary: string;
  };
  listing_verification: ListingVerification;
};

const listingFieldLabels: Record<string, string> = {
  listing_price: "Listing price ($)",
  status: "Status",
  days_on_market: "Days on market",
  beds: "Beds",
  baths: "Baths",
  sqft: "Square footage",
  hoa_fee: "HOA fees ($/mo)",
  property_tax: "Property taxes ($/yr)",
};

const listingFieldToSnapshotKey: Record<string, keyof ListingSnapshot> = {
  listing_price: "list_price",
  status: "status",
  days_on_market: "days_on_market",
  beds: "beds",
  baths: "baths",
  sqft: "sqft",
  hoa_fee: "hoa_fee",
  property_tax: "property_tax",
};

const numericSnapshotFields: Array<keyof ListingSnapshot> = [
  "list_price",
  "beds",
  "baths",
  "sqft",
  "hoa_fee",
  "property_tax",
];
const integerSnapshotFields: Array<keyof ListingSnapshot> = ["days_on_market"];

const creditBands = [
  { label: "650–700", value: 675 },
  { label: "700–750", value: 725 },
  { label: "750+", value: 780 },
];

const contingencyOptions = [
  { label: "Inspection", value: "inspection" },
  { label: "Appraisal", value: "appraisal" },
  { label: "Financing", value: "financing" },
];

const financingOptions = [
  { label: "Cash", value: "cash" },
  { label: "Conventional Loan", value: "conventional" },
  { label: "FHA Loan", value: "fha" },
  { label: "VA Loan", value: "va" },
  { label: "USDA Loan", value: "usda" },
  { label: "Jumbo Loan", value: "jumbo" },
  { label: "Other", value: "other" },
];

const closingDurations = [15, 21, 30, 45];

function formatCurrency(value?: number | null, suffix?: string) {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return "Unavailable";
  }
  return `$${value.toLocaleString()}${suffix ? ` ${suffix}` : ""}`;
}

function formatNumber(value?: number | null, suffix?: string) {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return "Unavailable";
  }
  return `${value.toLocaleString()}${suffix ? ` ${suffix}` : ""}`;
}

function buildObservedPayload(source: ListingSnapshot): Record<string, unknown> {
  const payload: Record<string, unknown> = {};
  (["list_price", "status", "beds", "baths", "sqft", "hoa_fee", "property_tax", "days_on_market"] as Array<
    keyof ListingSnapshot
  >).forEach((key) => {
    const value = source[key];
    if (value !== undefined && value !== null && value !== "") {
      if (typeof value === "string") {
        const trimmed = value.trim();
        if (trimmed) {
          payload[key] = trimmed;
        }
      } else {
        payload[key] = value;
      }
    }
  });
  return payload;
}

function normalizedIdentifier(propertyId: string, listingUrl: string) {
  return {
    property_id: propertyId.trim() || undefined,
    listing_url: listingUrl.trim() || undefined,
  };
}

function identifiersMatch(
  target: { property_id?: string; listing_url?: string } | null,
  propertyId: string,
  listingUrl: string,
) {
  if (!target) return false;
  const normalized = normalizedIdentifier(propertyId, listingUrl);
  return (
    (target.property_id || "") === (normalized.property_id || "") &&
    (target.listing_url || "") === (normalized.listing_url || "")
  );
}

type ListingVerificationSectionProps = {
  propertyId: string;
  listingUrl: string;
  onPropertyIdChange: (value: string) => void;
  onListingUrlChange: (value: string) => void;
  onVerify: () => void;
  verifying: boolean;
  verificationError: string | null;
  listingVerification: ListingVerification | null;
  verificationMatches: boolean;
  observedListing: ListingSnapshot;
  onObservedChange: (field: keyof ListingSnapshot, value: string) => void;
};

function ListingVerificationSection({
  propertyId,
  listingUrl,
  onPropertyIdChange,
  onListingUrlChange,
  onVerify,
  verifying,
  verificationError,
  listingVerification,
  verificationMatches,
  observedListing,
  onObservedChange,
}: ListingVerificationSectionProps) {
  const verifiedData = listingVerification?.reapi_listing || {};
  const missingFields = listingVerification?.missing_fields || [];
  const canVerify = Boolean(propertyId.trim().length >= 3 || listingUrl.trim().length >= 5);

  return (
    <div className="rounded-xl border border-slate-200 p-4">
      <div className="grid gap-4 md:grid-cols-[1fr_auto]">
        <div className="grid gap-4 md:grid-cols-2">
          <label className="text-sm font-medium text-slate-700">
            Property ID
            <input
              className="mt-1 w-full rounded border border-slate-200 p-2"
              value={propertyId}
              onChange={(e) => onPropertyIdChange(e.target.value)}
              placeholder="MLS or provider ID"
            />
          </label>
          <label className="text-sm font-medium text-slate-700">
            Listing URL
            <input
              className="mt-1 w-full rounded border border-slate-200 p-2"
              value={listingUrl}
              onChange={(e) => onListingUrlChange(e.target.value)}
              placeholder="https://..."
            />
          </label>
        </div>
        <button
          className="h-fit rounded bg-emerald-600 px-4 py-2 text-sm text-white disabled:opacity-50"
          onClick={onVerify}
          disabled={verifying || !canVerify}
        >
          {verifying ? "Verifying..." : "Verify listing"}
        </button>
      </div>
      {verificationError && <p className="mt-2 text-sm text-rose-600">{verificationError}</p>}
      {listingVerification ? (
        <>
          {!verificationMatches && (
            <p className="mt-3 text-xs font-medium text-amber-600">
              Listing identifier changed. Re-verify to refresh the market facts.
            </p>
          )}
          <p className="mt-4 text-xs font-semibold uppercase tracking-wide text-emerald-600">
            {listingVerification.source_label}
          </p>
          <div className="mt-2 grid gap-3 md:grid-cols-2">
            <div>
              <p className="text-xs font-semibold uppercase text-slate-500">Listing price (verified)</p>
              <p className="text-base font-semibold text-slate-900">
                {formatCurrency(verifiedData.list_price)}
                <span className="ml-2 text-xs font-medium uppercase tracking-wide text-emerald-600">
                  {listingVerification.source_label}
                </span>
              </p>
            </div>
            <div>
              <p className="text-xs font-semibold uppercase text-slate-500">Status</p>
              <p className="text-base font-semibold text-slate-900">{verifiedData.status || "Unavailable"}</p>
            </div>
            <div>
              <p className="text-xs font-semibold uppercase text-slate-500">Days on market</p>
              <p className="text-base font-semibold text-slate-900">{formatNumber(verifiedData.days_on_market)}</p>
            </div>
            <div>
              <p className="text-xs font-semibold uppercase text-slate-500">Beds / Baths</p>
              <p className="text-base font-semibold text-slate-900">
                {verifiedData.beds !== undefined && verifiedData.baths !== undefined
                  ? `${verifiedData.beds} / ${verifiedData.baths}`
                  : "Unavailable"}
              </p>
            </div>
            <div>
              <p className="text-xs font-semibold uppercase text-slate-500">Square footage</p>
              <p className="text-base font-semibold text-slate-900">{formatNumber(verifiedData.sqft, "sq ft")}</p>
            </div>
            <div>
              <p className="text-xs font-semibold uppercase text-slate-500">HOA</p>
              <p className="text-base font-semibold text-slate-900">{formatCurrency(verifiedData.hoa_fee, "/mo")}</p>
            </div>
            <div>
              <p className="text-xs font-semibold uppercase text-slate-500">Property taxes</p>
              <p className="text-base font-semibold text-slate-900">{formatCurrency(verifiedData.property_tax, "/yr")}</p>
            </div>
          </div>
          {listingVerification.confidence_notes.length > 0 && (
            <ul className="mt-4 list-disc pl-5 text-xs text-slate-600">
              {listingVerification.confidence_notes.map((note) => (
                <li key={note}>{note}</li>
              ))}
            </ul>
          )}
          <p className="mt-2 text-xs font-semibold uppercase text-slate-500">Fetched from live market data</p>
          {missingFields.length > 0 && (
            <div className="mt-4 rounded border border-dashed border-slate-300 p-3">
              <p className="text-xs font-semibold uppercase text-slate-500">Observed detail (unverified)</p>
              <p className="text-xs text-slate-500">
                These fields were unavailable from REAPI. Provide observed values to help contextualize discrepancies.
              </p>
              <div className="mt-3 grid gap-3 md:grid-cols-2">
                {missingFields.map((field) => {
                  const snapshotKey = listingFieldToSnapshotKey[field];
                  if (!snapshotKey) return null;
                  const label = listingFieldLabels[field] || field;
                  const isNumber = numericSnapshotFields.includes(snapshotKey) || integerSnapshotFields.includes(snapshotKey);
                  const value = observedListing[snapshotKey] ?? "";
                  return (
                    <label className="text-xs font-medium text-slate-600" key={field}>
                      {label}
                      <input
                        type={isNumber ? "number" : "text"}
                        className="mt-1 w-full rounded border border-slate-200 p-2 text-sm"
                        value={value as string | number}
                        onChange={(e) => onObservedChange(snapshotKey, e.target.value)}
                        placeholder="Unverified"
                      />
                    </label>
                  );
                })}
              </div>
            </div>
          )}
        </>
      ) : (
        <p className="mt-4 text-sm text-slate-600">
          Enter a property ID or listing URL and click verify to load authoritative listing facts.
        </p>
      )}
    </div>
  );
}

function ProgressMeter({ score }: { score: number }) {
  const clamped = Math.min(100, Math.max(0, score));
  const tone =
    clamped >= 85 ? "bg-emerald-500" : clamped >= 70 ? "bg-lime-500" : clamped >= 55 ? "bg-amber-500" : "bg-rose-500";
  return (
    <div className="space-y-1">
      <div className="flex justify-between text-xs font-semibold text-slate-600">
        <span>Offer Strength</span>
        <span>{clamped.toFixed(1)}%</span>
      </div>
      <div className="h-2 rounded-full bg-slate-200">
        <div className={`h-full rounded-full ${tone}`} style={{ width: `${clamped}%` }} />
      </div>
    </div>
  );
}

function OfferStrengthApp() {
  const [role, setRole] = useState<"landing" | "buyer" | "seller">("landing");
  return (
    <div className="mx-auto max-w-5xl space-y-6 p-6">
      <header className="text-center">
        <p className="text-sm uppercase tracking-wide text-slate-500">Offer Strength Analyzer</p>
        <h1 className="text-3xl font-semibold text-slate-900">Know exactly how your offer stacks up.</h1>
      </header>

      {role === "landing" && (
        <section className="grid gap-6 rounded-2xl bg-white p-6 shadow">
          <p className="text-lg text-slate-600">
            Choose the view that matches your role to capture inputs and see instant guidance backed by the scoring
            engine.
          </p>
          <div className="grid gap-4 md:grid-cols-2">
            <button
              className="rounded-xl border border-slate-200 p-6 text-left hover:border-blue-500"
              onClick={() => setRole("buyer")}
            >
              <h2 className="text-xl font-semibold">I&apos;m a Buyer</h2>
              <p className="text-sm text-slate-500">Score a single offer and see actionable suggestions.</p>
            </button>
            <button
              className="rounded-xl border border-slate-200 p-6 text-left hover:border-blue-500"
              onClick={() => setRole("seller")}
            >
              <h2 className="text-xl font-semibold">I&apos;m a Seller</h2>
              <p className="text-sm text-slate-500">Compare multiple offers and surface the strongest one.</p>
            </button>
          </div>
        </section>
      )}

      {role === "buyer" && <BuyerFlow onBack={() => setRole("landing")} />}
      {role === "seller" && <SellerFlow onBack={() => setRole("landing")} />}
    </div>
  );
}

function BuyerFlow({ onBack }: { onBack: () => void }) {
  const [step, setStep] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<BuyerResponse | null>(null);
  const [form, setForm] = useState<BuyerPayload>({
    property_id: "",
    listing_url: "",
    property_address: "",
    listing_price: 0,
    offer_price: 345000,
    financing_type: "conventional",
    credit_score: creditBands[1].value,
    down_payment_percent: 20,
    closing_days: 30,
    contingencies: ["inspection"],
    earnest_money: 5000,
    loan_preapproval: true,
    escalation_clause: false,
  });
  const [creditBand, setCreditBand] = useState(creditBands[1].label);
  const [listingVerification, setListingVerification] = useState<ListingVerification | null>(null);
  const [verifying, setVerifying] = useState(false);
  const [verificationError, setVerificationError] = useState<string | null>(null);
  const [observedListing, setObservedListing] = useState<ListingSnapshot>({});
  const [verifiedTarget, setVerifiedTarget] = useState<{ property_id?: string; listing_url?: string } | null>(null);

  const verificationMatches = listingVerification
    ? identifiersMatch(verifiedTarget, form.property_id, form.listing_url)
    : false;

  const currentStepLabel = ["Property Details", "Financing & Certainty", "Extras"][step];
  const validationMessages = [
    "Verify a listing (property ID or URL) and enter a positive offer price.",
    "Confirm down payment and earnest money are non-negative.",
    "",
  ];

  const isStepValid = (index: number): boolean => {
    if (index === 0) {
      const hasIdentifier = form.property_id.trim().length >= 3 || form.listing_url.trim().length >= 5;
      return hasIdentifier && verificationMatches && form.offer_price > 0;
    }
    if (index === 1) {
      return form.down_payment_percent >= 0 && form.earnest_money >= 0;
    }
    return true;
  };

  function handleObservedChange(field: keyof ListingSnapshot, rawValue: string) {
    setObservedListing((prev) => {
      const next = { ...prev };
      if (rawValue === "") {
        delete next[field];
        return next;
      }
      if (integerSnapshotFields.includes(field)) {
        const parsed = parseInt(rawValue, 10);
        if (Number.isFinite(parsed)) {
          next[field] = parsed;
        }
        return next;
      }
      if (numericSnapshotFields.includes(field)) {
        const parsed = parseFloat(rawValue);
        if (Number.isFinite(parsed)) {
          next[field] = parsed;
        }
        return next;
      }
      next[field] = rawValue;
      return next;
    });
  }

  async function handleVerifyListing() {
    const normalized = normalizedIdentifier(form.property_id, form.listing_url);
    if (!normalized.property_id && !normalized.listing_url) {
      setVerificationError("Enter a property ID or listing URL before verifying.");
      return;
    }
    setVerificationError(null);
    setVerifying(true);
    try {
      const payload: Record<string, unknown> = {
        ...(normalized.property_id ? { property_id: normalized.property_id } : {}),
        ...(normalized.listing_url ? { listing_url: normalized.listing_url } : {}),
      };
      const observedPayload = buildObservedPayload(observedListing);
      if (Object.keys(observedPayload).length) {
        payload.user_reference_listing = observedPayload;
      }
      const res = await fetch("/api/v1/listings/verify", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (!res.ok) {
        throw new Error(await res.text());
      }
      const data: ListingLookupResponse = await res.json();
      setListingVerification(data.listing_verification);
      setVerifiedTarget(normalized);
      const verifiedPrice = data.listing_verification.reapi_listing.list_price;
      const fallbackPrice =
        verifiedPrice ?? observedListing.list_price ?? form.listing_price ?? form.offer_price;
      setForm((prev) => ({ ...prev, listing_price: Number(fallbackPrice) || 0 }));
    } catch (err) {
      setVerificationError(err instanceof Error ? err.message : "Unable to verify listing.");
    } finally {
      setVerifying(false);
    }
  }

  async function submit() {
    setLoading(true);
    setError(null);
    try {
      const normalized = normalizedIdentifier(form.property_id, form.listing_url);
      const observedPayload = buildObservedPayload(observedListing);
      const body: Record<string, unknown> = {
        property_address: form.property_address,
        listing_price: form.listing_price,
        offer_price: form.offer_price,
        financing_type: form.financing_type,
        credit_score: form.credit_score,
        down_payment_percent: form.down_payment_percent,
        closing_days: form.closing_days,
        contingencies: form.contingencies,
        earnest_money: form.earnest_money,
        loan_preapproval: form.loan_preapproval,
        escalation_clause: form.escalation_clause,
      };
      if (normalized.property_id) body.property_id = normalized.property_id;
      if (normalized.listing_url) body.listing_url = normalized.listing_url;
      if (Object.keys(observedPayload).length) {
        body.user_reference_listing = observedPayload;
      }
      const res = await fetch("/api/v1/buyer/score", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      if (!res.ok) {
        throw new Error(await res.text());
      }
      setResult(await res.json());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to score offer.");
    } finally {
      setLoading(false);
    }
  }

  function handleContingencyChange(value: string, checked: boolean) {
    if (value === "none" && checked) {
      setForm({ ...form, contingencies: [] });
      return;
    }
    const next = checked ? [...form.contingencies, value] : form.contingencies.filter((c) => c !== value);
    setForm({ ...form, contingencies: next });
  }

  function handleCreditBand(label: string, numeric: number) {
    setCreditBand(label);
    setForm({ ...form, credit_score: numeric });
  }

  const formSteps = [
    <div className="space-y-4" key="property">
      <div className="grid gap-4 md:grid-cols-2">
        <label className="text-sm font-medium text-slate-700">
          Property address
          <input
            className="mt-1 w-full rounded border border-slate-200 p-2"
            value={form.property_address}
            onChange={(e) => setForm({ ...form, property_address: e.target.value })}
            placeholder="123 Main St, Austin, TX"
          />
        </label>
        <label className="text-sm font-medium text-slate-700">
          Offer price ($)
          <input
            type="number"
            className="mt-1 w-full rounded border border-slate-200 p-2"
            value={form.offer_price}
            onChange={(e) => setForm({ ...form, offer_price: Number(e.target.value) })}
          />
        </label>
        <label className="text-sm font-medium text-slate-700">
          Closing timeline (days)
          <select
            className="mt-1 w-full rounded border border-slate-200 p-2"
            value={form.closing_days}
            onChange={(e) => setForm({ ...form, closing_days: Number(e.target.value) })}
          >
            {closingDurations.map((days) => (
              <option key={days} value={days}>
                {days} days
              </option>
            ))}
          </select>
        </label>
      </div>
      <ListingVerificationSection
        propertyId={form.property_id}
        listingUrl={form.listing_url}
        onPropertyIdChange={(value) => setForm({ ...form, property_id: value })}
        onListingUrlChange={(value) => setForm({ ...form, listing_url: value })}
        onVerify={handleVerifyListing}
        verifying={verifying}
        verificationError={verificationError}
        listingVerification={listingVerification}
        verificationMatches={verificationMatches}
        observedListing={observedListing}
        onObservedChange={handleObservedChange}
      />
    </div>,
    <div className="grid gap-4 md:grid-cols-2" key="financing">
      <label className="text-sm font-medium text-slate-700">
        Payment type
        <select
          className="mt-1 w-full rounded border border-slate-200 p-2"
          value={form.financing_type}
          onChange={(e) => setForm({ ...form, financing_type: e.target.value })}
        >
          {financingOptions.map((opt) => (
            <option key={opt.value} value={opt.value}>
              {opt.label}
            </option>
          ))}
        </select>
      </label>
      <label className="text-sm font-medium text-slate-700">
        Down payment (%)
        <input
          type="number"
          className="mt-1 w-full rounded border border-slate-200 p-2"
          value={form.down_payment_percent}
          onChange={(e) => setForm({ ...form, down_payment_percent: Number(e.target.value) })}
        />
      </label>
      <label className="text-sm font-medium text-slate-700">
        Credit score range
        <select
          className="mt-1 w-full rounded border border-slate-200 p-2"
          value={creditBand}
          onChange={(e) => {
            const band = creditBands.find((b) => b.label === e.target.value);
            if (band) handleCreditBand(band.label, band.value);
          }}
        >
          {creditBands.map((band) => (
            <option key={band.label} value={band.label}>
              {band.label}
            </option>
          ))}
        </select>
      </label>
      <label className="text-sm font-medium text-slate-700">
        Earnest money ($)
        <span className="ml-1 text-xs text-slate-400" title="Money deposited to signal seriousness.">
          (?)
        </span>
        <input
          type="number"
          className="mt-1 w-full rounded border border-slate-200 p-2"
          value={form.earnest_money}
          onChange={(e) => setForm({ ...form, earnest_money: Number(e.target.value) })}
        />
      </label>
      <label className="text-sm font-medium text-slate-700">
        Loan pre-approval on file?
        <div className="mt-2 flex gap-4 text-sm text-slate-600">
          <label className="inline-flex items-center gap-2">
            <input
              type="radio"
              name="preapproval"
              checked={form.loan_preapproval}
              onChange={() => setForm({ ...form, loan_preapproval: true })}
            />
            Yes
          </label>
          <label className="inline-flex items-center gap-2">
            <input
              type="radio"
              name="preapproval"
              checked={!form.loan_preapproval}
              onChange={() => setForm({ ...form, loan_preapproval: false })}
            />
            No
          </label>
        </div>
      </label>
    </div>,
    <div className="grid gap-4 md:grid-cols-2" key="extras">
      <div>
        <p className="text-sm font-medium text-slate-700">
          Contingencies
          <span className="ml-1 text-xs text-slate-400" title="Clauses letting you back out if certain events happen.">
            (?)
          </span>
        </p>
        <div className="mt-2 space-y-2 text-sm text-slate-600">
          {contingencyOptions.map((option) => (
            <label className="flex items-center gap-2" key={option.value}>
              <input
                type="checkbox"
                checked={form.contingencies.includes(option.value)}
                onChange={(e) => handleContingencyChange(option.value, e.target.checked)}
              />
              {option.label}
            </label>
          ))}
          <label className="flex items-center gap-2">
            <input
              type="checkbox"
              checked={form.contingencies.length === 0}
              onChange={(e) => handleContingencyChange("none", e.target.checked)}
            />
            None
          </label>
        </div>
      </div>
      <label className="text-sm font-medium text-slate-700">
        Escalation clause included?
        <span className="ml-1 text-xs text-slate-400" title="Automatically increases your offer to beat competing bids.">
          (?)
        </span>
        <div className="mt-2 flex gap-4 text-sm text-slate-600">
          <label className="inline-flex items-center gap-2">
            <input
              type="radio"
              name="escalation"
              checked={form.escalation_clause}
              onChange={() => setForm({ ...form, escalation_clause: true })}
            />
            Yes
          </label>
          <label className="inline-flex items-center gap-2">
            <input
              type="radio"
              name="escalation"
              checked={!form.escalation_clause}
              onChange={() => setForm({ ...form, escalation_clause: false })}
            />
            No
          </label>
        </div>
      </label>
    </div>,
  ];

  return (
    <section className="space-y-4 rounded-2xl bg-white p-6 shadow-lg">
      <div className="flex items-center justify-between">
        <h2 className="text-xl font-semibold text-slate-900">Buyer Flow – {currentStepLabel}</h2>
        <button className="text-sm text-slate-500 hover:text-slate-700" onClick={onBack}>
          ← Back to role selection
        </button>
      </div>

      <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
        Step {step + 1} of {formSteps.length}
        <div className="h-px flex-1 bg-slate-200">
          <div className="h-full bg-blue-500" style={{ width: `${((step + 1) / formSteps.length) * 100}%` }} />
        </div>
      </div>

      {formSteps[step]}

      {!isStepValid(step) && validationMessages[step] && (
        <p className="text-xs text-rose-600">{validationMessages[step]}</p>
      )}

      <div className="flex justify-between">
        <button
          className="rounded border border-slate-200 px-4 py-2 text-sm text-slate-600 disabled:opacity-50"
          disabled={step === 0}
          onClick={() => setStep((prev) => Math.max(0, prev - 1))}
        >
          Previous
        </button>
        {step < formSteps.length - 1 ? (
          <button
            className="rounded bg-blue-600 px-4 py-2 text-sm text-white disabled:opacity-50"
            onClick={() => setStep(step + 1)}
            disabled={!isStepValid(step)}
          >
            Next
          </button>
        ) : (
          <button
            className="rounded bg-blue-600 px-5 py-2 text-sm text-white disabled:opacity-50"
            onClick={submit}
            disabled={loading || !isStepValid(step)}
          >
            {loading ? "Scoring..." : "Score Offer"}
          </button>
        )}
      </div>

      {error && <p className="text-sm text-rose-600">{error}</p>}

      {result && (
        <div className="rounded-xl border border-slate-100 bg-slate-50 p-5">
          <p className="text-sm font-semibold uppercase text-slate-500">Results</p>
          <h3 className="text-2xl font-semibold text-slate-900">
            {result.strength_classification} ({result.overall_score.toFixed(1)}%)
          </h3>
          <ProgressMeter score={result.overall_score} />
          <p className="mt-2 text-xs text-slate-500">
            Listing facts verified from live market data ({result.listing_verification.source_label}).
          </p>
          <p className="mt-2 text-sm text-slate-600">{result.ai_summary}</p>
          {result.recommended_range && (
            <p className="mt-2 text-sm text-slate-600">
              Suggested negotiating range: ${result.recommended_range.lower.toLocaleString()} – $
              {result.recommended_range.upper.toLocaleString()} ({result.recommended_range.rationale})
            </p>
          )}
          <div className="mt-3 grid gap-3 md:grid-cols-2">
            <div>
              <p className="text-xs font-semibold uppercase text-slate-500">Risk Indicators</p>
              <ul className="mt-1 list-disc pl-5 text-sm text-rose-600">
                {result.risk_flags.length ? (
                  result.risk_flags.map((flag) => <li key={flag}>{flag}</li>)
                ) : (
                  <li>No major risks</li>
                )}
              </ul>
            </div>
            <div>
              <p className="text-xs font-semibold uppercase text-slate-500">Suggestions</p>
              <ul className="mt-1 list-disc pl-5 text-sm text-slate-600">
                {result.negotiation_suggestions.map((sugg) => (
                  <li key={sugg.text}>
                    {sugg.text}
                    {sugg.projected_score && (
                      <span className="ml-1 text-xs text-slate-500">({sugg.projected_score.toFixed(0)}% projected)</span>
                    )}
                  </li>
                ))}
              </ul>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}

function SellerFlow({ onBack }: { onBack: () => void }) {
  const [step, setStep] = useState(0);
  const [propertyAddress, setPropertyAddress] = useState("");
  const [propertyId, setPropertyId] = useState("");
  const [listingUrl, setListingUrl] = useState("");
  const [offers, setOffers] = useState<SellerOffer[]>([]);
  const [draftOffer, setDraftOffer] = useState<SellerOffer>({
    offer_id: "offer-1",
    buyer_name: "",
    offer_price: 440000,
    financing_type: "conventional",
    credit_score: 720,
    down_payment_percent: 15,
    closing_days: 30,
    contingencies: ["inspection", "appraisal"],
    earnest_money: 6000,
    loan_preapproval: true,
    escalation_clause: false,
  });
  const [result, setResult] = useState<SellerResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [listingVerification, setListingVerification] = useState<ListingVerification | null>(null);
  const [verifying, setVerifying] = useState(false);
  const [verificationError, setVerificationError] = useState<string | null>(null);
  const [observedListing, setObservedListing] = useState<ListingSnapshot>({});
  const [verifiedTarget, setVerifiedTarget] = useState<{ property_id?: string; listing_url?: string } | null>(null);

  const verificationMatches = listingVerification
    ? identifiersMatch(verifiedTarget, propertyId, listingUrl)
    : false;
  const disabledNext =
    (step === 0 && (!propertyAddress.trim() || !verificationMatches)) || (step === 1 && offers.length === 0) || loading;

  function addOffer() {
    setOffers((prev) => [...prev, { ...draftOffer, contingencies: [...draftOffer.contingencies] }]);
    const nextIndex = extractOfferIndex(draftOffer.offer_id) + 1;
    setDraftOffer({ ...draftOffer, offer_id: `offer-${nextIndex}` });
  }

  function extractOfferIndex(value: string) {
    const numeric = Number(value.replace("offer-", ""));
    return Number.isFinite(numeric) ? numeric : offers.length + 1;
  }

  function removeOffer(id: string) {
    setOffers((prev) => prev.filter((offer) => offer.offer_id !== id));
  }

  function toggleContingency(current: SellerOffer, value: string, checked: boolean) {
    if (value === "none" && checked) {
      setDraftOffer({ ...current, contingencies: [] });
      return;
    }
    const next = checked ? [...current.contingencies, value] : current.contingencies.filter((c) => c !== value);
    setDraftOffer({ ...current, contingencies: next });
  }

  function handleObservedChange(field: keyof ListingSnapshot, rawValue: string) {
    setObservedListing((prev) => {
      const next = { ...prev };
      if (rawValue === "") {
        delete next[field];
        return next;
      }
      if (integerSnapshotFields.includes(field)) {
        const parsed = parseInt(rawValue, 10);
        if (Number.isFinite(parsed)) {
          next[field] = parsed;
        }
        return next;
      }
      if (numericSnapshotFields.includes(field)) {
        const parsed = parseFloat(rawValue);
        if (Number.isFinite(parsed)) {
          next[field] = parsed;
        }
        return next;
      }
      next[field] = rawValue;
      return next;
    });
  }

  async function handleVerifyListing() {
    const normalized = normalizedIdentifier(propertyId, listingUrl);
    if (!normalized.property_id && !normalized.listing_url) {
      setVerificationError("Enter a property ID or listing URL before verifying.");
      return;
    }
    setVerificationError(null);
    setVerifying(true);
    try {
      const payload: Record<string, unknown> = {
        ...(normalized.property_id ? { property_id: normalized.property_id } : {}),
        ...(normalized.listing_url ? { listing_url: normalized.listing_url } : {}),
      };
      const observedPayload = buildObservedPayload(observedListing);
      if (Object.keys(observedPayload).length) {
        payload.user_reference_listing = observedPayload;
      }
      const res = await fetch("/api/v1/listings/verify", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (!res.ok) {
        throw new Error(await res.text());
      }
      const data: ListingLookupResponse = await res.json();
      setListingVerification(data.listing_verification);
      setVerifiedTarget(normalized);
    } catch (err) {
      setVerificationError(err instanceof Error ? err.message : "Unable to verify listing.");
    } finally {
      setVerifying(false);
    }
  }

  async function submitComparison() {
    setLoading(true);
    setError(null);
    try {
      const normalized = normalizedIdentifier(propertyId, listingUrl);
      const observedPayload = buildObservedPayload(observedListing);
      const baseListingPrice =
        listingVerification?.reapi_listing.list_price ??
        observedListing.list_price ??
        (offers[0]?.offer_price ?? 0);
      const body: Record<string, unknown> = {
        property_address: propertyAddress,
        listing_price: baseListingPrice,
        offers,
      };
      if (normalized.property_id) body.property_id = normalized.property_id;
      if (normalized.listing_url) body.listing_url = normalized.listing_url;
      if (Object.keys(observedPayload).length) {
        body.user_reference_listing = observedPayload;
      }
      const res = await fetch("/api/v1/seller/compare", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      if (!res.ok) {
        throw new Error(await res.text());
      }
      setResult(await res.json());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to compare offers.");
    } finally {
      setLoading(false);
    }
  }

  const stepViews = [
    <div className="space-y-4" key="property">
      <label className="text-sm font-medium text-slate-700">
        Property address
        <input
          className="mt-1 w-full rounded border border-slate-200 p-2"
          value={propertyAddress}
          onChange={(e) => setPropertyAddress(e.target.value)}
          placeholder="456 Market St, Seattle, WA"
        />
      </label>
      <ListingVerificationSection
        propertyId={propertyId}
        listingUrl={listingUrl}
        onPropertyIdChange={setPropertyId}
        onListingUrlChange={setListingUrl}
        onVerify={handleVerifyListing}
        verifying={verifying}
        verificationError={verificationError}
        listingVerification={listingVerification}
        verificationMatches={verificationMatches}
        observedListing={observedListing}
        onObservedChange={handleObservedChange}
      />
    </div>,
    <div className="space-y-4" key="offers">
      <div className="grid gap-4 md:grid-cols-2">
        <label className="text-sm font-medium text-slate-700">
          Offer label
          <input
            className="mt-1 w-full rounded border border-slate-200 p-2"
            value={draftOffer.offer_id}
            onChange={(e) => setDraftOffer({ ...draftOffer, offer_id: e.target.value })}
          />
        </label>
        <label className="text-sm font-medium text-slate-700">
          Buyer name
          <input
            className="mt-1 w-full rounded border border-slate-200 p-2"
            value={draftOffer.buyer_name}
            onChange={(e) => setDraftOffer({ ...draftOffer, buyer_name: e.target.value })}
            placeholder="Optional"
          />
        </label>
        <label className="text-sm font-medium text-slate-700">
          Offer price ($)
          <input
            type="number"
            className="mt-1 w-full rounded border border-slate-200 p-2"
            value={draftOffer.offer_price}
            onChange={(e) => setDraftOffer({ ...draftOffer, offer_price: Number(e.target.value) })}
          />
        </label>
        <label className="text-sm font-medium text-slate-700">
          Payment type
          <select
            className="mt-1 w-full rounded border border-slate-200 p-2"
            value={draftOffer.financing_type}
            onChange={(e) => setDraftOffer({ ...draftOffer, financing_type: e.target.value })}
          >
            {financingOptions.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>
        </label>
        <label className="text-sm font-medium text-slate-700">
          Down payment (%)
          <input
            type="number"
            className="mt-1 w-full rounded border border-slate-200 p-2"
            value={draftOffer.down_payment_percent}
            onChange={(e) => setDraftOffer({ ...draftOffer, down_payment_percent: Number(e.target.value) })}
          />
        </label>
        <label className="text-sm font-medium text-slate-700">
          Credit score
          <input
            type="number"
            className="mt-1 w-full rounded border border-slate-200 p-2"
            value={draftOffer.credit_score}
            onChange={(e) => setDraftOffer({ ...draftOffer, credit_score: Number(e.target.value) })}
          />
        </label>
        <label className="text-sm font-medium text-slate-700">
          Closing days
          <select
            className="mt-1 w-full rounded border border-slate-200 p-2"
            value={draftOffer.closing_days}
            onChange={(e) => setDraftOffer({ ...draftOffer, closing_days: Number(e.target.value) })}
          >
            {closingDurations.map((days) => (
              <option key={days} value={days}>
                {days}
              </option>
            ))}
          </select>
        </label>
        <label className="text-sm font-medium text-slate-700">
          Earnest money ($)
          <input
            type="number"
            className="mt-1 w-full rounded border border-slate-200 p-2"
            value={draftOffer.earnest_money}
            onChange={(e) => setDraftOffer({ ...draftOffer, earnest_money: Number(e.target.value) })}
          />
        </label>
      </div>
      <div className="grid gap-4 md:grid-cols-2">
        <div>
          <p className="text-sm font-medium text-slate-700">
            Contingencies
            <span className="ml-1 text-xs text-slate-400" title="Clauses that let a buyer walk away.">(?)</span>
          </p>
          <div className="mt-2 space-y-2 text-sm text-slate-600">
            {contingencyOptions.map((option) => (
              <label className="flex items-center gap-2" key={option.value}>
                <input
                  type="checkbox"
                  checked={draftOffer.contingencies.includes(option.value)}
                  onChange={(e) => toggleContingency(draftOffer, option.value, e.target.checked)}
                />
                {option.label}
              </label>
            ))}
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={draftOffer.contingencies.length === 0}
                onChange={(e) => toggleContingency(draftOffer, "none", e.target.checked)}
              />
              None
            </label>
          </div>
        </div>
        <div className="grid gap-3 text-sm text-slate-700">
          <label className="flex items-center justify-between">
            Pre-approval provided?
            <input
              type="checkbox"
              checked={draftOffer.loan_preapproval}
              onChange={(e) => setDraftOffer({ ...draftOffer, loan_preapproval: e.target.checked })}
            />
          </label>
          <label className="flex items-center justify-between">
            Escalation clause?
            <input
              type="checkbox"
              checked={draftOffer.escalation_clause}
              onChange={(e) => setDraftOffer({ ...draftOffer, escalation_clause: e.target.checked })}
            />
          </label>
        </div>
      </div>
      <button className="rounded bg-slate-900 px-4 py-2 text-sm text-white" onClick={addOffer}>
        Add offer to compare
      </button>
      {offers.length > 0 && (
        <div className="rounded border border-dashed border-slate-300 p-4 text-sm text-slate-700">
          <p className="font-semibold">Offers queued</p>
          <ul className="mt-2 space-y-1">
            {offers.map((offer) => (
              <li className="flex items-center justify-between" key={offer.offer_id}>
                <span>
                  {offer.offer_id} • ${offer.offer_price.toLocaleString()} • {offer.financing_type.toUpperCase()}
                </span>
                <button className="text-xs text-rose-500" onClick={() => removeOffer(offer.offer_id)}>
                  remove
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>,
    <div className="space-y-4" key="review">
      <p className="text-sm text-slate-600">
        Ready to go! Review your offers below and run the comparison to rank them by strength.
      </p>
      {offers.length === 0 && <p className="text-sm text-rose-500">Add at least one offer to continue.</p>}
      {offers.length > 0 && (
        <table className="w-full text-sm text-slate-700">
          <thead>
            <tr className="text-left text-xs uppercase text-slate-400">
              <th className="py-1">Offer</th>
              <th className="py-1">Price</th>
              <th className="py-1">Payment</th>
              <th className="py-1">Closing</th>
              <th className="py-1">Contingencies</th>
            </tr>
          </thead>
          <tbody>
            {offers.map((offer) => (
              <tr key={offer.offer_id} className="border-t text-sm">
                <td className="py-2">{offer.offer_id}</td>
                <td className="py-2">${offer.offer_price.toLocaleString()}</td>
                <td className="py-2 capitalize">{offer.financing_type}</td>
                <td className="py-2">{offer.closing_days} days</td>
                <td className="py-2">{offer.contingencies.length ? offer.contingencies.join(", ") : "None"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>,
  ];

  return (
    <section className="space-y-4 rounded-2xl bg-white p-6 shadow-lg">
      <div className="flex items-center justify-between">
        <h2 className="text-xl font-semibold text-slate-900">Seller Flow</h2>
        <button className="text-sm text-slate-500 hover:text-slate-700" onClick={onBack}>
          ← Back to role selection
        </button>
      </div>
      <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
        Step {step + 1} of {stepViews.length}
        <div className="h-px flex-1 bg-slate-200">
          <div className="h-full bg-blue-500" style={{ width: `${((step + 1) / stepViews.length) * 100}%` }} />
        </div>
      </div>

      {stepViews[step]}

      <div className="flex justify-between">
        <button
          className="rounded border border-slate-200 px-4 py-2 text-sm text-slate-600 disabled:opacity-50"
          disabled={step === 0}
          onClick={() => setStep((prev) => Math.max(0, prev - 1))}
        >
          Previous
        </button>
        {step < stepViews.length - 1 ? (
          <button
            className="rounded bg-blue-600 px-4 py-2 text-sm text-white disabled:opacity-50"
            disabled={disabledNext}
            onClick={() => setStep(step + 1)}
          >
            Next
          </button>
        ) : (
          <button
            className="rounded bg-blue-600 px-5 py-2 text-sm text-white disabled:opacity-50"
            onClick={submitComparison}
            disabled={loading || offers.length === 0}
          >
            {loading ? "Ranking..." : "Compare Offers"}
          </button>
        )}
      </div>

      {error && <p className="text-sm text-rose-600">{error}</p>}

      {result && (
        <div className="rounded-xl border border-slate-100 bg-slate-50 p-5">
          <div className="flex flex-col gap-2 md:flex-row md:items-center md:justify-between">
            <div>
              <p className="text-xs font-semibold uppercase text-slate-500">Best Offer</p>
              <p className="text-lg font-semibold text-slate-900">
                {result.best_offer_recommendation.offer_id}
                {result.best_offer_recommendation.buyer_name && ` • ${result.best_offer_recommendation.buyer_name}`}
              </p>
              <p className="text-sm text-slate-600">{result.best_offer_recommendation.summary}</p>
            </div>
            <p className="text-sm text-slate-500">{result.ai_summary}</p>
          </div>
          <p className="mt-2 text-xs text-slate-500">
            Listing facts verified from live market data ({result.listing_verification.source_label}).
          </p>
          <table className="mt-4 w-full text-sm">
            <thead>
              <tr className="text-left text-xs uppercase text-slate-400">
                <th className="py-1">Offer</th>
                <th className="py-1">Score</th>
                <th className="py-1">Strength</th>
                <th className="py-1">Flags</th>
              </tr>
            </thead>
            <tbody>
              {result.ranked_offers.map((offer) => (
                <tr key={offer.offer_id} className="border-t">
                  <td className="py-2">{offer.offer_id}</td>
                  <td className="py-2">{offer.overall_score.toFixed(1)}%</td>
                  <td className="py-2">{offer.strength_classification}</td>
                  <td className="py-2">
                    <ul className="list-disc pl-5 text-xs text-rose-500">
                      {offer.risk_flags.length ? offer.risk_flags.map((flag) => <li key={flag}>{flag}</li>) : <li>None</li>}
                    </ul>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

const rootElement = document.getElementById("root");
if (rootElement) {
  ReactDOM.createRoot(rootElement).render(<OfferStrengthApp />);
}
