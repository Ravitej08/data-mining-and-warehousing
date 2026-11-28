export type IngestionRunType = "ingest" | "transform" | "warehouse_export";
export type IngestionRunStatus = "running" | "success" | "failed" | "partial";
export type RawProcessingStatus = "pending" | "processed" | "failed" | "skipped";

export type IngestionRawRecordCounts = Record<RawProcessingStatus, number>;

export type IngestionRun = {
  run_id: string;
  run_type: IngestionRunType;
  pipeline_name: string | null;
  source_name: string | null;
  status: IngestionRunStatus;
  started_at: string | null;
  completed_at: string | null;
  watermark: string | null;
  records_fetched: number;
  records_inserted: number;
  records_updated: number;
  raw_records: IngestionRawRecordCounts;
  error_message: string | null;
};

export type IngestionSource = {
  source_name: string;
  source_type: "api" | "rss" | "manual";
  base_url: string | null;
  is_active: boolean;
  created_at: string | null;
  latest_run: IngestionRun | null;
  raw_records: IngestionRawRecordCounts;
};

export type IngestionStatusResponse = {
  sources: IngestionSource[];
  runs: IngestionRun[];
  raw_records: IngestionRawRecordCounts;
};

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? "/api").replace(/\/$/, "");
const rawStatuses: RawProcessingStatus[] = ["pending", "processed", "failed", "skipped"];

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function isRunType(value: unknown): value is IngestionRunType {
  return value === "ingest" || value === "transform" || value === "warehouse_export";
}

function isRunStatus(value: unknown): value is IngestionRunStatus {
  return value === "running" || value === "success" || value === "failed" || value === "partial";
}

function isRawCounts(value: unknown): value is IngestionRawRecordCounts {
  return (
    isRecord(value) &&
    rawStatuses.every((status) => typeof value[status] === "number")
  );
}

function isRun(value: unknown): value is IngestionRun {
  if (!isRecord(value)) return false;
  return (
    typeof value.run_id === "string" &&
    isRunType(value.run_type) &&
    isRunStatus(value.status) &&
    (typeof value.pipeline_name === "string" || value.pipeline_name === null) &&
    (typeof value.source_name === "string" || value.source_name === null) &&
    (typeof value.started_at === "string" || value.started_at === null) &&
    (typeof value.completed_at === "string" || value.completed_at === null) &&
    (typeof value.watermark === "string" || value.watermark === null) &&
    typeof value.records_fetched === "number" &&
    typeof value.records_inserted === "number" &&
    typeof value.records_updated === "number" &&
    isRawCounts(value.raw_records) &&
    (typeof value.error_message === "string" || value.error_message === null)
  );
}

function isSource(value: unknown): value is IngestionSource {
  if (!isRecord(value)) return false;
  return (
    typeof value.source_name === "string" &&
    (value.source_type === "api" || value.source_type === "rss" || value.source_type === "manual") &&
    (typeof value.base_url === "string" || value.base_url === null) &&
    typeof value.is_active === "boolean" &&
    (typeof value.created_at === "string" || value.created_at === null) &&
    (value.latest_run === null || isRun(value.latest_run)) &&
    isRawCounts(value.raw_records)
  );
}

function isIngestionStatus(value: unknown): value is IngestionStatusResponse {
  return (
    isRecord(value) &&
    Array.isArray(value.sources) &&
    value.sources.every(isSource) &&
    Array.isArray(value.runs) &&
    value.runs.every(isRun) &&
    isRawCounts(value.raw_records)
  );
}

async function responseError(response: Response): Promise<string> {
  try {
    const body: unknown = await response.json();
    if (isRecord(body)) {
      if (typeof body.error === "string") return body.error;
      if (typeof body.detail === "string") return body.detail;
    }
  } catch {
    return `Ingestion status request failed with status ${response.status}.`;
  }
  return `Ingestion status request failed with status ${response.status}.`;
}

export async function fetchIngestionStatus(): Promise<IngestionStatusResponse> {
  const response = await fetch(`${API_BASE_URL}/ingestion/status`);
  if (!response.ok) {
    throw new Error(await responseError(response));
  }

  const body: unknown = await response.json();
  if (!isIngestionStatus(body)) {
    throw new Error("The ingestion service returned an unexpected response.");
  }
  return body;
}
