
export type AccountRole = "student" | "faculty" | "researcher" | "admin";

export type AccountInterest = {
  topic_id: string;
  name: string;
};

export type AccountProfile = {
  user_id: string;
  email?: string;
  role: AccountRole;
  department_id: string | null;
  department_name: string | null;
  programme_id: string | null;
  programme_name: string | null;
  full_name: string;
  bio: string | null;
  profile_image_url: string | null;
  personal_website: string | null;
  publication_url: string | null;
  research_interests_text: string | null;
  created_at: string | null;
  interests: AccountInterest[];
};

export type Department = {
  department_id: string;
  name: string;
  code: string | null;
  description: string | null;
};

export type Programme = {
  programme_id: string;
  department_id: string;
  name: string;
  level: string;
};

export type Topic = {
  topic_id: string;
  name: string;
  description: string | null;
};

export type Person = AccountProfile & {
  is_following: boolean;
};

export type FollowSummary = {
  members: Array<{
    user_id: string;
    full_name: string;
    role: AccountRole;
    department_id: string | null;
    department_name: string | null;
  }>;
  topics: Array<{
    topic_id: string;
    name: string;
  }>;
};

export type RegistrationRequest = {
  email: string;
  password: string;
  role: Exclude<AccountRole, "admin">;
  full_name: string;
  department_id?: string | null;
  programme_id?: string | null;
};

export type ProfileUpdate = Partial<Pick<
  AccountProfile,
  | "full_name"
  | "department_id"
  | "programme_id"
  | "bio"
  | "profile_image_url"
  | "personal_website"
  | "publication_url"
  | "research_interests_text"
>> & {
  topic_ids?: string[];
};

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? "/api").replace(/\/$/, "");

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function isAccountRole(value: unknown): value is AccountRole {
  return value === "student"
    || value === "faculty"
    || value === "researcher"
    || value === "admin";
}

function isInterest(value: unknown): value is AccountInterest {
  return isRecord(value)
    && typeof value.topic_id === "string"
    && typeof value.name === "string";
}

function isFollowSummary(value: unknown): value is FollowSummary {
  return isRecord(value)
    && Array.isArray(value.members)
    && value.members.every((member) => isRecord(member)
      && typeof member.user_id === "string"
      && typeof member.full_name === "string"
      && isAccountRole(member.role)
      && (typeof member.department_id === "string" || member.department_id === null)
      && (typeof member.department_name === "string" || member.department_name === null))
    && Array.isArray(value.topics)
    && value.topics.every((topic) => isRecord(topic)
      && typeof topic.topic_id === "string"
      && typeof topic.name === "string");
}

function isAccountProfile(value: unknown): value is AccountProfile {
  return isRecord(value)
    && typeof value.user_id === "string"
    && (typeof value.email === "string" || value.email === undefined)
    && isAccountRole(value.role)
    && (typeof value.department_id === "string" || value.department_id === null)
    && (typeof value.department_name === "string" || value.department_name === null)
    && (typeof value.programme_id === "string" || value.programme_id === null)
    && (typeof value.programme_name === "string" || value.programme_name === null)
    && typeof value.full_name === "string"
    && (typeof value.bio === "string" || value.bio === null)
    && (typeof value.profile_image_url === "string" || value.profile_image_url === null)
    && (typeof value.personal_website === "string" || value.personal_website === null)
    && (typeof value.publication_url === "string" || value.publication_url === null)
    && (typeof value.research_interests_text === "string" || value.research_interests_text === null)
    && (typeof value.created_at === "string" || value.created_at === null)
    && Array.isArray(value.interests)
    && value.interests.every(isInterest);
}

function isPerson(value: unknown): value is Person {
  if (!isRecord(value) || typeof value.is_following !== "boolean") {
    return false;
  }
  return isAccountProfile(value);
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
    let message = `Request failed with status ${response.status}.`;

    try {
      const body: unknown = await response.json();
      if (isRecord(body) && typeof body.error === "string") {
        message = body.error;
      }
    } catch {
      // Keep the status-based message.
    }

    throw new Error(message);
  }

  return response;
}

async function profileFromResponse(response: Response): Promise<AccountProfile> {
  const body: unknown = await response.json();

  if (!isRecord(body) || !isAccountProfile(body.user)) {
    throw new Error("The account service returned an unexpected profile.");
  }

  return body.user;
}

export async function fetchCurrentAccount(): Promise<AccountProfile | null> {
  const response = await fetch(`${API_BASE_URL}/me`, {
    credentials: "include",
  });

  if (response.status === 401) return null;

  if (!response.ok) {
    throw new Error(`Account request failed with status ${response.status}.`);
  }

  return profileFromResponse(response);
}

export async function registerAccount(input: RegistrationRequest): Promise<AccountProfile> {
  return profileFromResponse(await request("/auth/register", {
    method: "POST",
    body: JSON.stringify(input),
  }));
}

export async function loginAccount(email: string, password: string): Promise<AccountProfile> {
  return profileFromResponse(await request("/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  }));
}

export async function logoutAccount(): Promise<void> {
  await request("/auth/logout", { method: "POST" });
}

export async function updateAccountProfile(input: ProfileUpdate): Promise<AccountProfile> {
  return profileFromResponse(await request("/me", {
    method: "PATCH",
    body: JSON.stringify(input),
  }));
}

export async function fetchDepartments(): Promise<Department[]> {
  const response = await request("/departments");
  const body: unknown = await response.json();

  if (
    !Array.isArray(body)
    || !body.every((value) => isRecord(value)
      && typeof value.department_id === "string"
      && typeof value.name === "string"
      && (typeof value.code === "string" || value.code === null)
      && (typeof value.description === "string" || value.description === null))
  ) {
    throw new Error("The account service returned invalid departments.");
  }

  return body as Department[];
}

export async function fetchProgrammes(departmentId: string): Promise<Programme[]> {
  const params = new URLSearchParams({
    department_id: departmentId,
  });

  const response = await request(`/programmes?${params.toString()}`);
  const body: unknown = await response.json();

  if (
    !Array.isArray(body)
    || !body.every((value) => isRecord(value)
      && typeof value.programme_id === "string"
      && typeof value.department_id === "string"
      && typeof value.name === "string"
      && typeof value.level === "string")
  ) {
    throw new Error("The account service returned invalid programmes.");
  }

  return body as Programme[];
}

export async function fetchTopics(): Promise<Topic[]> {
  const response = await request("/topics");
  const body: unknown = await response.json();

  if (
    !Array.isArray(body)
    || !body.every((value) => isRecord(value)
      && typeof value.topic_id === "string"
      && typeof value.name === "string"
      && (typeof value.description === "string" || value.description === null))
  ) {
    throw new Error("The account service returned invalid topics.");
  }

  return body as Topic[];
}

export async function fetchFollowSummary(): Promise<FollowSummary> {
  const response = await request("/me/follows");
  const body: unknown = await response.json();

  if (!isFollowSummary(body)) {
    throw new Error("The account service returned invalid follow data.");
  }

  return body;
}

export async function fetchPeople(query: string, departmentId?: string): Promise<Person[]> {
  const params = new URLSearchParams({ q: query });

  if (departmentId) {
    params.set("department_id", departmentId);
  }

  const response = await request(`/people?${params.toString()}`);
  const body: unknown = await response.json();

  if (
    !isRecord(body)
    || !Array.isArray(body.people)
    || !body.people.every(isPerson)
  ) {
    throw new Error("The account service returned invalid directory results.");
  }

  return body.people;
}

export async function fetchPerson(userId: string): Promise<AccountProfile> {
  return profileFromResponse(await request(`/people/${encodeURIComponent(userId)}`));
}

export async function setPersonFollow(userId: string, follow: boolean): Promise<void> {
  await request(`/people/${encodeURIComponent(userId)}/follow`, {
    method: follow ? "POST" : "DELETE",
  });
}

export async function setTopicFollow(topicId: string, follow: boolean): Promise<void> {
  await request(`/topics/${encodeURIComponent(topicId)}/follow`, {
    method: follow ? "POST" : "DELETE",
  });
}
