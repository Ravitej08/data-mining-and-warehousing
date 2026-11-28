export type LibraryAuthor = {
  author_id: string;
  full_name: string;
  author_order: number;
};

export type LibraryItem = {
  item_id: string;
  item_type: "paper" | "article" | "link";
  title: string;
  abstract: string | null;
  doi: string | null;
  arxiv_id: string | null;
  canonical_url: string | null;
  publication_date: string | null;
  publisher: string | null;
  journal_name: string | null;
  citation_count: number;
  authors: LibraryAuthor[];
  save_count: number;
  is_saved: boolean;
};

export type SavedResearch = LibraryItem & {
  saved_item_id: string;
  private_note: string | null;
  saved_at: string;
  collection_id: string | null;
  collection_name: string | null;
};

export type ResearchCollection = {
  collection_id: string;
  name: string;
  description: string | null;
  is_private: boolean;
  created_at: string;
  item_count: number;
};

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? "/api").replace(/\/$/, "");

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function isLibraryAuthor(value: unknown): value is LibraryAuthor {
  return isRecord(value)
    && typeof value.author_id === "string"
    && typeof value.full_name === "string"
    && typeof value.author_order === "number";
}

function hasLibraryItemFields(value: Record<string, unknown>): boolean {
  return typeof value.item_id === "string"
    && (value.item_type === "paper" || value.item_type === "article" || value.item_type === "link")
    && typeof value.title === "string"
    && (typeof value.abstract === "string" || value.abstract === null)
    && (typeof value.doi === "string" || value.doi === null)
    && (typeof value.arxiv_id === "string" || value.arxiv_id === null)
    && (typeof value.canonical_url === "string" || value.canonical_url === null)
    && (typeof value.publication_date === "string" || value.publication_date === null)
    && (typeof value.publisher === "string" || value.publisher === null)
    && (typeof value.journal_name === "string" || value.journal_name === null)
    && typeof value.citation_count === "number"
    && Array.isArray(value.authors)
    && value.authors.every(isLibraryAuthor)
    && typeof value.save_count === "number"
    && typeof value.is_saved === "boolean";
}

function isLibraryItem(value: unknown): value is LibraryItem {
  return isRecord(value) && hasLibraryItemFields(value);
}

function isSavedResearch(value: unknown): value is SavedResearch {
  if (!isRecord(value) || !hasLibraryItemFields(value)) return false;
  return typeof value.saved_item_id === "string"
    && (typeof value.private_note === "string" || value.private_note === null)
    && typeof value.saved_at === "string"
    && (typeof value.collection_id === "string" || value.collection_id === null)
    && (typeof value.collection_name === "string" || value.collection_name === null);
}

function isCollection(value: unknown): value is ResearchCollection {
  return isRecord(value)
    && typeof value.collection_id === "string"
    && typeof value.name === "string"
    && (typeof value.description === "string" || value.description === null)
    && typeof value.is_private === "boolean"
    && typeof value.created_at === "string"
    && typeof value.item_count === "number";
}

async function request(path: string, init?: RequestInit): Promise<Response> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    credentials: "include",
    headers: {
      ...(init?.body ? { "content-type": "application/json" } : {}),
      ...init?.headers,
    },
  });
  if (!response.ok) {
    let message = `Library request failed with status ${response.status}.`;
    try {
      const body: unknown = await response.json();
      if (isRecord(body) && typeof body.error === "string") message = body.error;
    } catch {
      // Keep the status-based message for non-JSON responses.
    }
    throw new Error(message);
  }
  return response;
}

export async function fetchLibraryItems(query = ""): Promise<LibraryItem[]> {
  const params = new URLSearchParams({ q: query });
  const response = await request(`/library/items?${params}`);
  const body: unknown = await response.json();
  if (!isRecord(body) || !Array.isArray(body.items) || !body.items.every(isLibraryItem)) {
    throw new Error("The library service returned invalid research items.");
  }
  return body.items;
}

export async function fetchLibraryItem(itemId: string): Promise<LibraryItem> {
  const response = await request(`/library/items/${encodeURIComponent(itemId)}`);
  const body: unknown = await response.json();
  if (!isRecord(body) || !isLibraryItem(body.item)) {
    throw new Error("The library service returned an invalid research item.");
  }
  return body.item;
}

export async function fetchSavedResearch(query = "", collectionId?: string): Promise<SavedResearch[]> {
  const params = new URLSearchParams({ q: query });
  if (collectionId) params.set("collection_id", collectionId);
  const response = await request(`/library/saves?${params}`);
  const body: unknown = await response.json();
  if (!isRecord(body) || !Array.isArray(body.items) || !body.items.every(isSavedResearch)) {
    throw new Error("The library service returned invalid saved research.");
  }
  return body.items;
}

export async function saveResearch(input: {
  item_id?: string;
  doi?: string;
  arxiv_id?: string;
  url?: string;
  title?: string;
  collection_id?: string | null;
  private_note?: string | null;
}): Promise<SavedResearch> {
  const response = await request("/library/saves", {
    method: "POST",
    body: JSON.stringify(input),
  });
  const body: unknown = await response.json();
  if (!isRecord(body) || !isSavedResearch(body.item)) {
    throw new Error("The library service returned an invalid saved item.");
  }
  return body.item;
}

export async function updateSavedResearch(
  itemId: string,
  input: { collection_id?: string | null; private_note?: string | null },
): Promise<void> {
  await request(`/library/saves/${encodeURIComponent(itemId)}`, {
    method: "PATCH",
    body: JSON.stringify(input),
  });
}

export async function removeSavedResearch(itemId: string): Promise<void> {
  await request(`/library/saves/${encodeURIComponent(itemId)}`, { method: "DELETE" });
}

export async function fetchCollections(): Promise<ResearchCollection[]> {
  const response = await request("/library/collections");
  const body: unknown = await response.json();
  if (!isRecord(body) || !Array.isArray(body.collections) || !body.collections.every(isCollection)) {
    throw new Error("The library service returned invalid collections.");
  }
  return body.collections;
}

export async function createCollection(input: {
  name: string;
  description?: string | null;
}): Promise<ResearchCollection> {
  const response = await request("/library/collections", {
    method: "POST",
    body: JSON.stringify({ ...input, is_private: true }),
  });
  const body: unknown = await response.json();
  if (!isRecord(body) || !isCollection(body.collection)) {
    throw new Error("The library service returned an invalid collection.");
  }
  return body.collection;
}

export async function updateCollection(
  collectionId: string,
  input: { name?: string; description?: string | null; is_private?: boolean },
): Promise<void> {
  await request(`/library/collections/${encodeURIComponent(collectionId)}`, {
    method: "PATCH",
    body: JSON.stringify(input),
  });
}

export async function fetchCollection(collectionId: string): Promise<{
  collection: Omit<ResearchCollection, "item_count">;
  items: SavedResearch[];
}> {
  const response = await request(`/library/collections/${encodeURIComponent(collectionId)}`);
  const body: unknown = await response.json();
  if (
    !isRecord(body)
    || !isRecord(body.collection)
    || typeof body.collection.collection_id !== "string"
    || typeof body.collection.name !== "string"
    || (typeof body.collection.description !== "string" && body.collection.description !== null)
    || typeof body.collection.is_private !== "boolean"
    || typeof body.collection.created_at !== "string"
    || !Array.isArray(body.items)
    || !body.items.every(isSavedResearch)
  ) {
    throw new Error("The library service returned invalid collection details.");
  }
  return {
    collection: {
      collection_id: body.collection.collection_id,
      name: body.collection.name,
      description: body.collection.description,
      is_private: body.collection.is_private,
      created_at: body.collection.created_at,
    },
    items: body.items,
  };
}

export async function deleteCollection(collectionId: string): Promise<void> {
  await request(`/library/collections/${encodeURIComponent(collectionId)}`, { method: "DELETE" });
}

export async function fetchAlsoSaved(itemId: string): Promise<Array<{
  item_id: string;
  title: string;
  canonical_url: string | null;
  doi: string | null;
  arxiv_id: string | null;
  shared_savers: number;
  save_count: number;
}>> {
  const response = await request(`/library/items/${encodeURIComponent(itemId)}/also-saved`);
  const body: unknown = await response.json();
  const isRecommendation = (item: unknown): item is {
    item_id: string;
    title: string;
    canonical_url: string | null;
    doi: string | null;
    arxiv_id: string | null;
    shared_savers: number;
    save_count: number;
  } => isRecord(item)
    && typeof item.item_id === "string"
    && typeof item.title === "string"
    && (typeof item.canonical_url === "string" || item.canonical_url === null)
    && (typeof item.doi === "string" || item.doi === null)
    && (typeof item.arxiv_id === "string" || item.arxiv_id === null)
    && typeof item.shared_savers === "number"
    && typeof item.save_count === "number";
  if (
    !isRecord(body)
    || !Array.isArray(body.items)
    || !body.items.every(isRecommendation)
  ) {
    throw new Error("The library service returned invalid recommendations.");
  }
  return body.items;
}
