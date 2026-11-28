export type AssistantCitation = {
  source_ref: string;
  item_id: string;
  title: string;
  authors: string[];
  year: number | null;
  doi: string | null;
  arxiv_id: string | null;
  url: string | null;
  evidence_type: "abstract";
};

export type AssistantAnswerResponse = {
  answer: string;
  insufficient_evidence: boolean;
  citations: AssistantCitation[];
  retrieved_passages: Array<{
    source_ref: string;
    item_id: string;
    title: string;
    year: number | null;
    excerpt: string;
    truncated: boolean;
  }>;
  research_gap_suggestions: string[];
};

export type PaperSummary = {
  research_objective: string;
  problem_addressed: string;
  methodology: string;
  main_findings: string;
  limitations: string;
  potential_future_research: string[];
};

export type PaperSummaryResponse = {
  summary: PaperSummary;
  citation: AssistantCitation;
  evidence_note: string;
};

export type PaperComparison = {
  objectives: string;
  methodologies: string;
  datasets: string;
  findings: string;
  limitations: string;
  contributions: string;
  unavailable_information: string[];
};

export type PaperComparisonResponse = {
  comparison: PaperComparison;
  citations: AssistantCitation[];
  evidence_note: string;
};

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? "/api").replace(/\/$/, "");

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function isStringArray(value: unknown): value is string[] {
  return Array.isArray(value) && value.every((item) => typeof item === "string");
}

function isCitation(value: unknown): value is AssistantCitation {
  return (
    isRecord(value) &&
    typeof value.source_ref === "string" &&
    typeof value.item_id === "string" &&
    typeof value.title === "string" &&
    isStringArray(value.authors) &&
    (typeof value.year === "number" || value.year === null) &&
    (typeof value.doi === "string" || value.doi === null) &&
    (typeof value.arxiv_id === "string" || value.arxiv_id === null) &&
    (typeof value.url === "string" || value.url === null) &&
    value.evidence_type === "abstract"
  );
}

function isRetrievedPassage(value: unknown): value is AssistantAnswerResponse["retrieved_passages"][number] {
  return isRecord(value)
    && typeof value.source_ref === "string"
    && typeof value.item_id === "string"
    && typeof value.title === "string"
    && (typeof value.year === "number" || value.year === null)
    && typeof value.excerpt === "string"
    && typeof value.truncated === "boolean";
}

function isAnswerResponse(value: unknown): value is AssistantAnswerResponse {
  return (
    isRecord(value) &&
    typeof value.answer === "string" &&
    typeof value.insufficient_evidence === "boolean" &&
    Array.isArray(value.citations) &&
    value.citations.every(isCitation) &&
    Array.isArray(value.retrieved_passages) &&
    value.retrieved_passages.every(isRetrievedPassage) &&
    isStringArray(value.research_gap_suggestions)
  );
}

function isPaperSummary(value: unknown): value is PaperSummary {
  return (
    isRecord(value) &&
    typeof value.research_objective === "string" &&
    typeof value.problem_addressed === "string" &&
    typeof value.methodology === "string" &&
    typeof value.main_findings === "string" &&
    typeof value.limitations === "string" &&
    isStringArray(value.potential_future_research)
  );
}

function isPaperSummaryResponse(value: unknown): value is PaperSummaryResponse {
  return (
    isRecord(value) &&
    isPaperSummary(value.summary) &&
    isCitation(value.citation) &&
    typeof value.evidence_note === "string"
  );
}

function isPaperComparison(value: unknown): value is PaperComparison {
  return (
    isRecord(value) &&
    typeof value.objectives === "string" &&
    typeof value.methodologies === "string" &&
    typeof value.datasets === "string" &&
    typeof value.findings === "string" &&
    typeof value.limitations === "string" &&
    typeof value.contributions === "string" &&
    isStringArray(value.unavailable_information)
  );
}

function isPaperComparisonResponse(value: unknown): value is PaperComparisonResponse {
  return (
    isRecord(value) &&
    isPaperComparison(value.comparison) &&
    Array.isArray(value.citations) &&
    value.citations.every(isCitation) &&
    typeof value.evidence_note === "string"
  );
}

async function getErrorMessage(response: Response): Promise<string> {
  try {
    const body: unknown = await response.json();
    if (isRecord(body)) {
      if (typeof body.error === "string") return body.error;
      if (typeof body.detail === "string") return body.detail;
    }
  } catch {
    return `Research assistant request failed with status ${response.status}.`;
  }
  return `Research assistant request failed with status ${response.status}.`;
}

async function postAssistantRequest<T>(
  path: string,
  payload: unknown,
  isResponse: (value: unknown) => value is T,
): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!response.ok) throw new Error(await getErrorMessage(response));

  const body: unknown = await response.json();
  if (!isResponse(body)) {
    throw new Error("The research assistant returned an unexpected response.");
  }
  return body;
}

export function askResearchAssistant(question: string): Promise<AssistantAnswerResponse> {
  return postAssistantRequest("/assistant/ask", { question }, isAnswerResponse);
}

export function summarizeResearchPaper(itemId: string): Promise<PaperSummaryResponse> {
  return postAssistantRequest("/assistant/summarize", { item_id: itemId }, isPaperSummaryResponse);
}

export function compareResearchPapers(itemIds: string[]): Promise<PaperComparisonResponse> {
  return postAssistantRequest("/assistant/compare", { item_ids: itemIds }, isPaperComparisonResponse);
}
