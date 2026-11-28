export interface AnalyticsFilters {
  start_date?: string;
  end_date?: string;
  department_id?: string;
  topic_id?: string;
  user_id?: string;
  source?: string;
}

export interface AnalyticsOverview {
  generated_at: string;
  engine: string;
  filters: AnalyticsFilters;
  overview: {
    total_members: number;
    total_papers: number;
    real_papers: number;
    total_saved_papers: number;
    total_posts: number;
    total_comments: number;
    total_discussions: number;
    total_searches: number;
    total_views: number;
  };
  members_by_department: Array<{
    department_id: string;
    department_name: string;
    code: string;
    is_active: boolean;
    member_count: number;
    faculty_count: number;
    researcher_count: number;
    student_count: number;
  }>;
  engagement_over_time: Array<{
    month: string;
    searches: number;
    views: number;
    saves: number;
  }>;
  activity_by_department: Array<Record<string, string | number | boolean | null>>;
  topics_by_department_over_time: Array<{
    department_name: string;
    topic_name: string;
    month: string;
    activity_count: number;
  }>;
  cross_department_collaboration: Array<{
    source_department: string;
    target_department: string;
    edge_count: number;
    total_weight: number;
  }>;
  most_saved_papers: Array<{
    item_id: string;
    title: string;
    primary_source: string;
    publication_year: number | null;
    citation_count: number;
    is_synthetic: boolean;
    filtered_save_count: number;
    total_save_count: number;
  }>;
  most_discussed_papers: Array<{
    item_id: string;
    title: string;
    primary_source: string;
    publication_year: number | null;
    is_synthetic: boolean;
    post_count: number;
    comment_count: number;
    upvote_count: number;
  }>;
  most_popular_topics: Array<{
    topic_id: string;
    topic_name: string;
    paper_count: number;
    save_count: number;
    post_count: number;
    engagement_count: number;
  }>;
  publication_trends: Array<{
    year: number;
    source: string;
    paper_count: number;
  }>;
  filter_options: {
    departments: Array<{
      department_id: string;
      department_name: string;
      code: string;
      is_active: boolean;
    }>;
    topics: Array<{ topic_id: string; topic_name: string }>;
    members: Array<{
      user_id: string;
      full_name: string;
      role: string;
      department_id: string | null;
    }>;
    sources: Array<{ source: string }>;
  };
}

export interface AnalyticsDrilldown {
  level: "university" | "department" | "topic" | "member";
  items?: Array<Record<string, any>>;
  department?: Record<string, any> | null;
  topic?: Record<string, any> | null;
  members?: Array<Record<string, any>>;
  papers?: Array<Record<string, any>>;
  member?: Record<string, any> | null;
  topics?: Array<Record<string, any>>;
  recent_saves?: Array<Record<string, any>>;
  recent_posts?: Array<Record<string, any>>;
}

function queryString(values: object): string {
  const params = new URLSearchParams();

  for (const [key, value] of Object.entries(values)) {
    if (value) params.set(key, String(value));
  }

  return params.toString();
}

async function request<T>(url: string): Promise<T> {
  const response = await fetch(url, {
    credentials: "include",
    headers: { Accept: "application/json" },
  });

  const payload = await response.json().catch(() => null) as
    | (T & { error?: string })
    | null;

  if (!response.ok) {
    throw new Error(
      payload?.error ?? `Analytics request failed (${response.status}).`,
    );
  }

  if (!payload) {
    throw new Error("The analytics service returned an empty response.");
  }

  return payload;
}

export async function refreshAnalytics(): Promise<{ status?: string; [key: string]: unknown }> {
  const response = await fetch("/api/analytics/refresh", {
    method: "POST",
    credentials: "include",
    headers: { Accept: "application/json" },
  });
  const payload = await response.json().catch(() => null) as
    | ({ error?: string; [key: string]: unknown })
    | null;
  if (!response.ok) {
    throw new Error(payload?.error ?? `Analytics refresh failed (${response.status}).`);
  }
  if (!payload) throw new Error("The analytics refresh returned an empty response.");
  return payload;
}

export function fetchAnalyticsOverview(
  filters: AnalyticsFilters = {},
): Promise<AnalyticsOverview> {
  const query = queryString(filters);

  return request<AnalyticsOverview>(
    `/api/analytics/overview${query ? `?${query}` : ""}`,
  );
}

export function fetchAnalyticsDrilldown(
  filters: AnalyticsFilters & {
    level: AnalyticsDrilldown["level"];
  },
): Promise<AnalyticsDrilldown> {
  const query = queryString(filters);

  return request<AnalyticsDrilldown>(
    `/api/analytics/drilldown${query ? `?${query}` : ""}`,
  );
}
