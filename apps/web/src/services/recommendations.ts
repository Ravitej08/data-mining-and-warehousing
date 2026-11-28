export type RecommendedPaper = {
  item_id: string;
  title: string;
  abstract: string | null;
  doi: string | null;
  arxiv_id: string | null;
  canonical_url: string | null;
  year: number | null;
  citation_count: number;
  save_count: number;
  authors: Array<{ author_id: string; full_name: string }>;
  topics: Array<{ topic_id: string; name: string }>;
  is_synthetic: boolean;
  score: number;
  reasons: string[];
};

export type RecommendedPerson = {
  user_id: string;
  full_name: string;
  role: string;
  department_id: string | null;
  department_name: string | null;
  programme_name: string | null;
  research_interests_text: string | null;
  interests: Array<{ topic_id: string; name: string }>;
  score: number;
  reasons: string[];
};

export type RecommendationsResponse = {
  user_id: string;
  generated_at: string;
  paper_mode: string;
  people_mode: string;
  papers: RecommendedPaper[];
  people: RecommendedPerson[];
};

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? "/api").replace(/\/$/, "");

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function isNamedId(value: unknown): value is { topic_id: string; name: string } {
  return isRecord(value) && typeof value.topic_id === "string" && typeof value.name === "string";
}

function isPaper(value: unknown): value is RecommendedPaper {
  return isRecord(value)
    && typeof value.item_id === "string"
    && typeof value.title === "string"
    && (typeof value.abstract === "string" || value.abstract === null)
    && (typeof value.doi === "string" || value.doi === null)
    && (typeof value.arxiv_id === "string" || value.arxiv_id === null)
    && (typeof value.canonical_url === "string" || value.canonical_url === null)
    && (typeof value.year === "number" || value.year === null)
    && typeof value.citation_count === "number"
    && typeof value.save_count === "number"
    && Array.isArray(value.authors)
    && value.authors.every((author) => isRecord(author)
      && typeof author.author_id === "string"
      && typeof author.full_name === "string")
    && Array.isArray(value.topics)
    && value.topics.every(isNamedId)
    && typeof value.is_synthetic === "boolean"
    && typeof value.score === "number"
    && Array.isArray(value.reasons)
    && value.reasons.every((reason) => typeof reason === "string");
}

function isPerson(value: unknown): value is RecommendedPerson {
  return isRecord(value)
    && typeof value.user_id === "string"
    && typeof value.full_name === "string"
    && typeof value.role === "string"
    && (typeof value.department_id === "string" || value.department_id === null)
    && (typeof value.department_name === "string" || value.department_name === null)
    && (typeof value.programme_name === "string" || value.programme_name === null)
    && (typeof value.research_interests_text === "string" || value.research_interests_text === null)
    && Array.isArray(value.interests)
    && value.interests.every(isNamedId)
    && typeof value.score === "number"
    && Array.isArray(value.reasons)
    && value.reasons.every((reason) => typeof reason === "string");
}

export async function fetchRecommendations(limit = 10): Promise<RecommendationsResponse> {
  const response = await fetch(`${API_BASE_URL}/recommendations?limit=${limit}`, {
    credentials: "include",
    headers: { Accept: "application/json" },
  });
  const body: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    const message = isRecord(body) && typeof body.error === "string"
      ? body.error
      : `Recommendation request failed with status ${response.status}.`;
    throw new Error(message);
  }
  if (!isRecord(body)
    || typeof body.user_id !== "string"
    || typeof body.generated_at !== "string"
    || typeof body.paper_mode !== "string"
    || typeof body.people_mode !== "string"
    || !Array.isArray(body.papers)
    || !body.papers.every(isPaper)
    || !Array.isArray(body.people)
    || !body.people.every(isPerson)) {
    throw new Error("The recommendation service returned an unexpected response.");
  }
  return body as RecommendationsResponse;
}
