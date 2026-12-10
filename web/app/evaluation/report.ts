export type Dataset = "holdout" | "development" | "vision";
export const datasets: Record<Dataset, string> = {
  holdout: "Test de régression", development: "Cas fournis", vision: "Vision · VehiDE",
};
export const percent = (value: number | null | undefined) => value == null ? "—" :
  new Intl.NumberFormat("fr-FR", { style: "percent", maximumFractionDigits: 1 }).format(value);
export const number = (value: number) => new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 1 }).format(value);
export const routes: Record<string, string> = {
  automatic: "Automatique", human_review: "Revue humaine", fraud_review: "Revue fraude",
};
export const decisions: Record<string, string> = {
  covered: "Couvert", not_covered: "Non couvert", undetermined: "À examiner",
};
type Outcome = "tp" | "tn" | "fp" | "fn";
type Confusion = Record<Outcome, number>;
type Classification = Confusion & { precision: number | null; recall: number | null; f1: number | null };
export type FraudMode = "fraud_at_0_60" | "fraud_review_route";
export type CaseRow = {
  claim_id: string; scenario?: string; expected_decision: string; actual_decision: string;
  expected_route: string; actual_route: string; decision_correct: boolean; route_correct: boolean;
  fraud_score: number; fraud_at_0_60?: Outcome; fraud_review_route?: Outcome;
};
type BaseReport = {
  sample_size: number; cases: CaseRow[];
  metrics: {
    decision_accuracy: number; route_accuracy: number; human_review_rate: number;
    latency_ms_mean: number; latency_ms_p95: number; api_cost_eur_per_claim: number;
  };
};
export type Holdout = BaseReport & { metrics: {
  fraud_at_0_60: Classification; fraud_review_route: Classification;
  claims_with_invalid_citations: number; estimate_field_exact_match: number; estimate_fields_measured: number;
  required_clauses_recall: number;
}};
export type Development = BaseReport & {
  metrics: { fraud_confusion: Confusion; fraud_high_risk_precision: number; fraud_high_risk_recall: number;
    fraud_high_risk_f1: number; invalid_citation_rate: number; required_clause_recall: number };
  perturbations: { name: string; passed: boolean; expected_route: string; route: string }[];
};
export type PhotoDetection = { status: string; confidence?: number };
export type Vision = {
  split: string; dataset: string; class_names: string[];
  test_metrics: { map50: number; map50_95: number; precision: number; recall: number };
  exported_history_last_epoch?: number;
  examples: { claim_id?: string; confidence_threshold: number;
    photos: (PhotoDetection & { file: string; label?: string; previous?: PhotoDetection })[] };
};
export type Report = { kind: "holdout"; data: Holdout } | { kind: "development"; data: Development } | { kind: "vision"; data: Vision };
