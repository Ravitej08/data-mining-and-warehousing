export type SearchMode = "keyword" | "semantic" | "hybrid";

export type ResearchItemAuthor = {
  author_id: string;
  name: string;
};

export type ResearchItemSource = {
  source: string;
  external_id: string;
  url: string | null;
};

export type ResearchSearchResult = {
  item_id: string;
  title: string;
  abstract: string | null;
  authors: ResearchItemAuthor[];
  year: number | null;
  doi: string | null;
  arxiv_id: string | null;
  openalex_ids: string[];
  sources: ResearchItemSource[];
  is_synthetic: boolean;
  score: number;
  signals: Record<string, unknown>;
};

export type ResearchSearchResponse = {
  query: string;
  mode: SearchMode;
  limit: number;
  offset: number;
  has_more: boolean;
  candidate_count?: number;
  results: ResearchSearchResult[];
};

export type ResearchSearchRequest = {
  query: string;
  mode: SearchMode;
  limit?: number;
  offset?: number;
};

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? "/api").replace(/\/$/, "");

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function isSearchMode(value: unknown): value is SearchMode {
  return value === "keyword" || value === "semantic" || value === "hybrid";
}

function isSearchResult(value: unknown): value is ResearchSearchResult {
  if (!isRecord(value)) return false;
  return (
    typeof value.item_id === "string" &&
    typeof value.title === "string" &&
    (typeof value.abstract === "string" || value.abstract === null) &&
    Array.isArray(value.authors) &&
    value.authors.every(
      (author) =>
        isRecord(author) &&
        typeof author.author_id === "string" &&
        typeof author.name === "string",
    ) &&
    (typeof value.year === "number" || value.year === null) &&
    (typeof value.doi === "string" || value.doi === null) &&
    (typeof value.arxiv_id === "string" || value.arxiv_id === null) &&
    Array.isArray(value.openalex_ids) &&
    value.openalex_ids.every((id) => typeof id === "string") &&
    Array.isArray(value.sources) &&
    value.sources.every(
      (source) =>
        isRecord(source) &&
        typeof source.source === "string" &&
        typeof source.external_id === "string" &&
        (typeof source.url === "string" || source.url === null),
    ) &&
    typeof value.score === "number" &&
    typeof value.is_synthetic === "boolean" &&
    isRecord(value.signals)
  );
}

function isSearchResponse(value: unknown): value is ResearchSearchResponse {
  return (
    isRecord(value) &&
    typeof value.query === "string" &&
    isSearchMode(value.mode) &&
    typeof value.limit === "number" &&
    typeof value.offset === "number" &&
    typeof value.has_more === "boolean" &&
    (value.candidate_count === undefined || typeof value.candidate_count === "number") &&
    Array.isArray(value.results) &&
    value.results.every(isSearchResult)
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
    return `Search request failed with status ${response.status}.`;
  }
  return `Search request failed with status ${response.status}.`;
}

export async function searchResearchItems(
  request: ResearchSearchRequest,
): Promise<ResearchSearchResponse> {
  const response = await fetch(`${API_BASE_URL}/search`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({
      query: request.query,
      mode: request.mode,
      limit: request.limit ?? 10,
      offset: request.offset ?? 0,
    }),
  });

  if (!response.ok) {
    throw new Error(await responseError(response));
  }

  const body: unknown = await response.json();
  if (!isSearchResponse(body)) {
    throw new Error("The search service returned an unexpected response.");
  }
  return body;
}
