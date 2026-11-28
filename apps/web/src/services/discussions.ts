export type DiscussionAuthor = {
  user_id: string;
  full_name: string;
  role: string;
  department_name: string | null;
};

export type DiscussionTopic = {
  topic_id: string;
  name: string;
};

export type DiscussionPaper = {
  item_id: string;
  title: string;
  canonical_url: string | null;
  doi: string | null;
  arxiv_id: string | null;
};

export type DiscussionLink = {
  post_link_id: string;
  url: string;
  label: string | null;
};

export type DiscussionPost = {
  post_id: string;
  content: string;
  visibility: "public" | "university" | "followers";
  created_at: string;
  author: DiscussionAuthor;
  topics: DiscussionTopic[];
  papers: DiscussionPaper[];
  links: DiscussionLink[];
  upvote_count: number;
  comment_count: number;
  is_upvoted: boolean;
};

export type DiscussionComment = {
  comment_id: string;
  post_id: string;
  parent_comment_id: string | null;
  content: string;
  created_at: string;
  author: DiscussionAuthor;
};

export type CreateDiscussionRequest = {
  content: string;
  visibility: DiscussionPost["visibility"];
  topic_ids: string[];
  item_ids: string[];
  links: Array<{ url: string; label?: string | null }>;
};

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? "/api").replace(/\/$/, "");

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function isAuthor(value: unknown): value is DiscussionAuthor {
  return isRecord(value)
    && typeof value.user_id === "string"
    && typeof value.full_name === "string"
    && typeof value.role === "string"
    && (typeof value.department_name === "string" || value.department_name === null);
}

function isPost(value: unknown): value is DiscussionPost {
  return isRecord(value)
    && typeof value.post_id === "string"
    && typeof value.content === "string"
    && (value.visibility === "public" || value.visibility === "university" || value.visibility === "followers")
    && typeof value.created_at === "string"
    && isAuthor(value.author)
    && Array.isArray(value.topics)
    && value.topics.every((topic) => isRecord(topic) && typeof topic.topic_id === "string" && typeof topic.name === "string")
    && Array.isArray(value.papers)
    && value.papers.every((paper) => isRecord(paper)
      && typeof paper.item_id === "string"
      && typeof paper.title === "string"
      && (typeof paper.canonical_url === "string" || paper.canonical_url === null)
      && (typeof paper.doi === "string" || paper.doi === null)
      && (typeof paper.arxiv_id === "string" || paper.arxiv_id === null))
    && Array.isArray(value.links)
    && value.links.every((link) => isRecord(link)
      && typeof link.post_link_id === "string"
      && typeof link.url === "string"
      && (typeof link.label === "string" || link.label === null))
    && typeof value.upvote_count === "number"
    && typeof value.comment_count === "number"
    && typeof value.is_upvoted === "boolean";
}

function isComment(value: unknown): value is DiscussionComment {
  return isRecord(value)
    && typeof value.comment_id === "string"
    && typeof value.post_id === "string"
    && (typeof value.parent_comment_id === "string" || value.parent_comment_id === null)
    && typeof value.content === "string"
    && typeof value.created_at === "string"
    && isAuthor(value.author);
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
    let message = `Discussion request failed with status ${response.status}.`;
    try {
      const body: unknown = await response.json();
      if (isRecord(body) && typeof body.error === "string") message = body.error;
    } catch {
      // Retain the status-based message for non-JSON responses.
    }
    throw new Error(message);
  }
  return response;
}

export async function fetchDiscussions(options: {
  feed: boolean;
  query?: string;
  topicId?: string;
}): Promise<DiscussionPost[]> {
  const params = new URLSearchParams({ feed: String(options.feed), q: options.query ?? "" });
  if (options.topicId) params.set("topic_id", options.topicId);
  const response = await request(`/posts?${params.toString()}`);
  const body: unknown = await response.json();
  if (!isRecord(body) || !Array.isArray(body.posts) || !body.posts.every(isPost)) {
    throw new Error("The discussion service returned invalid posts.");
  }
  return body.posts;
}

export async function fetchDiscussion(postId: string): Promise<{
  post: DiscussionPost;
  comments: DiscussionComment[];
}> {
  const response = await request(`/posts/${encodeURIComponent(postId)}`);
  const body: unknown = await response.json();
  if (!isRecord(body) || !isPost(body.post) || !Array.isArray(body.comments) || !body.comments.every(isComment)) {
    throw new Error("The discussion service returned invalid thread data.");
  }
  return { post: body.post, comments: body.comments };
}

export async function createDiscussion(input: CreateDiscussionRequest): Promise<DiscussionPost> {
  const response = await request("/posts", { method: "POST", body: JSON.stringify(input) });
  const body: unknown = await response.json();
  if (!isRecord(body) || !isPost(body.post)) {
    throw new Error("The discussion service returned an invalid post.");
  }
  return body.post;
}

export async function createComment(
  postId: string,
  input: { content: string; parent_comment_id?: string | null },
): Promise<DiscussionComment> {
  const response = await request(`/posts/${encodeURIComponent(postId)}/comments`, {
    method: "POST",
    body: JSON.stringify(input),
  });
  const body: unknown = await response.json();
  if (!isRecord(body) || !isComment(body.comment)) {
    throw new Error("The discussion service returned an invalid comment.");
  }
  return body.comment;
}

export async function setPostUpvote(postId: string, upvoted: boolean): Promise<void> {
  await request(`/posts/${encodeURIComponent(postId)}/upvote`, { method: upvoted ? "POST" : "DELETE" });
}
