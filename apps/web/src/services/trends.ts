export type TrendPeriod = "7d" | "30d" | "90d";

export type TrendActivityCounts = {
  searches: number;
  saves: number;
  discussions: number;
  views: number;
  clicks: number;
};

export type TrendingTopic = {
  topic_id: string;
  topic_name: string;
  activity_count: number;
  previous_activity_count: number;
  activity_counts: TrendActivityCounts;
  previous_activity_counts: TrendActivityCounts;
  growth_percent: number | null;
  is_sudden_increase: boolean;
};

export type ActivitySeriesPoint = TrendActivityCounts & {
  date: string;
  total: number;
};

export type TrendsResponse = {
  period: TrendPeriod;
  period_days: number;
  window_start: string;
  window_end: string;
  generated_at: string;
  minimum_reliable_activity: number;
  minimum_baseline_activity: number;
  spike_growth_threshold_percent: number;
  topics: TrendingTopic[];
  activity_series: ActivitySeriesPoint[];
  has_activity: boolean;
};

export type DetectedActivityFlag = {
  account_ref: string;
  detector_name: "repeated_search" | "repetitive_post";
  event_count: number;
  observed_date: string;
  reason: string;
  automatic_action: "none";
};

export type StoredActivityFlag = {
  flag_id: string;
  account_ref: string;
  detector_name: string;
  anomaly_score: number | null;
  reason: string;
  status: "open" | "confirmed" | "dismissed";
  created_at: string;
};

export type MonitoringResponse = {
  period: TrendPeriod;
  period_days: number;
  generated_at: string;
  detector_policy: {
    repeated_searches_per_utc_day: number;
    identical_posts_per_utc_day: number;
    automatic_action: "none";
  };
  detected_flags: DetectedActivityFlag[];
  stored_flags: StoredActivityFlag[];
};

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? "/api").replace(/\/$/, "");
const activityTypes = ["searches", "saves", "discussions", "views", "clicks"] as const;
const trendPeriods: TrendPeriod[] = ["7d", "30d", "90d"];

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function isActivityCounts(value: unknown): value is TrendActivityCounts {
  return (
    isRecord(value) &&
    activityTypes.every((type) => typeof value[type] === "number" && Number.isFinite(value[type]))
  );
}

function isTrendPeriod(value: unknown): value is TrendPeriod {
  return typeof value === "string" && trendPeriods.some((period) => period === value);
}

function isTrendingTopic(value: unknown): value is TrendingTopic {
  return (
    isRecord(value) &&
    typeof value.topic_id === "string" &&
    typeof value.topic_name === "string" &&
    typeof value.activity_count === "number" &&
    typeof value.previous_activity_count === "number" &&
    isActivityCounts(value.activity_counts) &&
    isActivityCounts(value.previous_activity_counts) &&
    (typeof value.growth_percent === "number" || value.growth_percent === null) &&
    typeof value.is_sudden_increase === "boolean"
  );
}

function isActivitySeriesPoint(value: unknown): value is ActivitySeriesPoint {
  return (
    isRecord(value) &&
    typeof value.date === "string" &&
    typeof value.total === "number" &&
    isActivityCounts(value)
  );
}

function isTrendsResponse(value: unknown): value is TrendsResponse {
  return (
    isRecord(value) &&
    isTrendPeriod(value.period) &&
    typeof value.period_days === "number" &&
    typeof value.window_start === "string" &&
    typeof value.window_end === "string" &&
    typeof value.generated_at === "string" &&
    typeof value.minimum_reliable_activity === "number" &&
    typeof value.minimum_baseline_activity === "number" &&
    typeof value.spike_growth_threshold_percent === "number" &&
    Array.isArray(value.topics) &&
    value.topics.every(isTrendingTopic) &&
    Array.isArray(value.activity_series) &&
    value.activity_series.every(isActivitySeriesPoint) &&
    typeof value.has_activity === "boolean"
  );
}

function isDetectedFlag(value: unknown): value is DetectedActivityFlag {
  return (
    isRecord(value) &&
    typeof value.account_ref === "string" &&
    (value.detector_name === "repeated_search" || value.detector_name === "repetitive_post") &&
    typeof value.event_count === "number" &&
    typeof value.observed_date === "string" &&
    typeof value.reason === "string" &&
    value.automatic_action === "none"
  );
}

function isStoredFlag(value: unknown): value is StoredActivityFlag {
  return (
    isRecord(value) &&
    typeof value.flag_id === "string" &&
    typeof value.account_ref === "string" &&
    typeof value.detector_name === "string" &&
    (typeof value.anomaly_score === "number" || value.anomaly_score === null) &&
    typeof value.reason === "string" &&
    (value.status === "open" || value.status === "confirmed" || value.status === "dismissed") &&
    typeof value.created_at === "string"
  );
}

function isMonitoringResponse(value: unknown): value is MonitoringResponse {
  return (
    isRecord(value) &&
    isTrendPeriod(value.period) &&
    typeof value.period_days === "number" &&
    typeof value.generated_at === "string" &&
    isRecord(value.detector_policy) &&
    typeof value.detector_policy.repeated_searches_per_utc_day === "number" &&
    typeof value.detector_policy.identical_posts_per_utc_day === "number" &&
    value.detector_policy.automatic_action === "none" &&
    Array.isArray(value.detected_flags) &&
    value.detected_flags.every(isDetectedFlag) &&
    Array.isArray(value.stored_flags) &&
    value.stored_flags.every(isStoredFlag)
  );
}

async function responseError(response: Response, feature: string): Promise<string> {
  try {
    const body: unknown = await response.json();
    if (isRecord(body)) {
      if (typeof body.error === "string") return body.error;
      if (typeof body.detail === "string") return body.detail;
    }
  } catch {
    return `${feature} request failed with status ${response.status}.`;
  }
  return `${feature} request failed with status ${response.status}.`;
}

async function getResponse(path: string, feature: string): Promise<unknown> {
  const response = await fetch(`${API_BASE_URL}${path}`);
  if (!response.ok) {
    throw new Error(await responseError(response, feature));
  }
  return response.json();
}

export async function fetchTrends(period: TrendPeriod): Promise<TrendsResponse> {
  const body = await getResponse(`/trends?period=${encodeURIComponent(period)}`, "Trends");
  if (!isTrendsResponse(body)) {
    throw new Error("The trends service returned an unexpected response.");
  }
  return body;
}

export async function fetchMonitoring(period: TrendPeriod): Promise<MonitoringResponse> {
  const body = await getResponse(`/monitoring?period=${encodeURIComponent(period)}`, "Monitoring");
  if (!isMonitoringResponse(body)) {
    throw new Error("The monitoring service returned an unexpected response.");
  }
  return body;
}
