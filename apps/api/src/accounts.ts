import { randomBytes, scrypt, timingSafeEqual } from "node:crypto";
import type { FastifyInstance, FastifyReply, FastifyRequest } from "fastify";
import { z } from "zod";

type AccountRole = "student" | "faculty" | "researcher" | "admin";
export type DatabaseRow = Record<string, unknown>;

interface QueryResult {
  rows: DatabaseRow[];
}

interface AccountDbClient {
  query(sql: string, values?: unknown[]): Promise<QueryResult>;
  release(): void;
}

export interface AccountDatabase {
  query(sql: string, values?: unknown[]): Promise<QueryResult>;
  connect(): Promise<AccountDbClient>;
}

const RegisterSchema = z.object({
  email: z.string().trim().email().max(255).transform((value) => value.toLowerCase()),
  password: z.string().min(12).max(128),
  role: z.enum(["student", "faculty", "researcher", "admin"]).default("student"),
  full_name: z.string().trim().min(1).max(150),
  department_id: z.string().uuid().nullable().optional(),
  programme_id: z.string().uuid().nullable().optional(),
  bio: z.string().trim().max(2000).nullable().optional(),
  profile_image_url: z.string().trim().url().max(2048).nullable().optional(),
  personal_website: z.string().trim().url().max(2048).nullable().optional(),
  publication_url: z.string().trim().url().max(2048).nullable().optional(),
  research_interests_text: z.string().trim().max(2000).nullable().optional(),
  admin_registration_code: z.string().max(256).optional(),
}).strict();

const ProfileUpdateSchema = z.object({
  full_name: z.string().trim().min(1).max(150).optional(),
  department_id: z.string().uuid().nullable().optional(),
    programme_id: z.string().uuid().nullable().optional(),
  bio: z.string().trim().max(2000).nullable().optional(),
  profile_image_url: z.string().trim().url().max(2048).nullable().optional(),
  personal_website: z.string().trim().url().max(2048).nullable().optional(),
  publication_url: z.string().trim().url().max(2048).nullable().optional(),
  research_interests_text: z.string().trim().max(2000).nullable().optional(),
  topic_ids: z.array(z.string().uuid()).max(50).optional(),
}).strict().refine((value) => new Set(value.topic_ids ?? []).size === (value.topic_ids ?? []).length, {
  message: "Topic IDs must be unique",
});

const ListPeopleSchema = z.object({
  q: z.string().trim().max(150).default(""),
  department_id: z.string().uuid().optional(),
  limit: z.coerce.number().int().min(1).max(50).default(20),
  offset: z.coerce.number().int().min(0).max(1000).default(0),
}).strict();

const DUMMY_PASSWORD_HASH = `scrypt$${"0".repeat(32)}$${"0".repeat(128)}`;
const SESSION_COOKIE = "chanakya_session";
const SESSION_MAX_AGE = 60 * 60 * 12;

const PROFILE_QUERY = `
  SELECT u.user_id, u.email, u.role,
       u.department_id, d.name AS department_name,
       u.programme_id, p.name AS programme_name,
         u.full_name, u.bio, u.profile_image_url, u.personal_website,
         u.publication_url, u.research_interests_text, u.created_at,
         COALESCE((
           SELECT json_agg(json_build_object('topic_id', t.topic_id, 'name', t.name) ORDER BY t.name)
           FROM user_interests ui JOIN topics t ON t.topic_id = ui.topic_id
           WHERE ui.user_id = u.user_id
         ), '[]'::json) AS interests
  FROM users u
  LEFT JOIN departments d ON d.department_id = u.department_id
  LEFT JOIN programmes p ON p.programme_id = u.programme_id
`;

function derivePassword(password: string, salt: string): Promise<Buffer> {
  return new Promise((resolve, reject) => {
    scrypt(password, salt, 64, (error, derivedKey) => {
      if (error) {
        reject(error);
        return;
      }
      resolve(Buffer.from(derivedKey));
    });
  });
}

export async function hashPassword(password: string): Promise<string> {
  const salt = randomBytes(16).toString("hex");
  const key = await derivePassword(password, salt);
  return `scrypt$${salt}$${key.toString("hex")}`;
}

export async function verifyPassword(password: string, encodedHash: string): Promise<boolean> {
  const [algorithm, salt, encodedKey] = encodedHash.split("$");
  if (
    algorithm !== "scrypt"
    || !salt
    || !/^[a-f0-9]{32}$/i.test(salt)
    || !encodedKey
    || !/^[a-f0-9]{128}$/i.test(encodedKey)
  ) {
    return false;
  }

  const expected = Buffer.from(encodedKey, "hex");
  const actual = await derivePassword(password, salt);
  return timingSafeEqual(actual, expected);
}

function isRecord(value: unknown): value is DatabaseRow {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function stringValue(value: unknown): string {
  return typeof value === "string" ? value : "";
}

function nullableString(value: unknown): string | null {
  return typeof value === "string" ? value : null;
}

function toRole(value: unknown): AccountRole {
  if (value === "student" || value === "faculty" || value === "researcher" || value === "admin") {
    return value;
  }
  throw new Error("Database returned an unsupported account role");
}

function toProfile(row: DatabaseRow, includeEmail = false): DatabaseRow {
  const rawInterests = row.interests;
  const interests = Array.isArray(rawInterests)
    ? rawInterests.filter(isRecord).map((interest) => ({
      topic_id: stringValue(interest.topic_id),
      name: stringValue(interest.name),
    }))
    : [];
  const profile: DatabaseRow = {
    user_id: stringValue(row.user_id),
    role: toRole(row.role),
    department_id: nullableString(row.department_id),
    department_name: nullableString(row.department_name),
    programme_id: nullableString(row.programme_id),
    programme_name: nullableString(row.programme_name),
    full_name: stringValue(row.full_name),
    bio: nullableString(row.bio),
    profile_image_url: nullableString(row.profile_image_url),
    personal_website: nullableString(row.personal_website),
    publication_url: nullableString(row.publication_url),
    research_interests_text: nullableString(row.research_interests_text),
    created_at: row.created_at instanceof Date ? row.created_at.toISOString() : nullableString(row.created_at),
    interests,
  };
  if (includeEmail) profile.email = stringValue(row.email);
  return profile;
}

function getToken(request: FastifyRequest): string | null {
  const authorization = request.headers.authorization;
  if (authorization?.startsWith("Bearer ")) {
    return authorization.slice("Bearer ".length);
  }
  const cookie = request.headers.cookie?.split(";").map((part) => part.trim())
    .find((part) => part.startsWith(`${SESSION_COOKIE}=`));
  return cookie ? cookie.slice(SESSION_COOKIE.length + 1) : null;
}

function setSessionCookie(reply: FastifyReply, token: string, secure: boolean): void {
  const secureAttribute = secure ? "; Secure" : "";
  reply.header(
    "Set-Cookie",
    `${SESSION_COOKIE}=${token}; HttpOnly; SameSite=Lax; Path=/; Max-Age=${SESSION_MAX_AGE}${secureAttribute}`,
  );
}

function clearSessionCookie(reply: FastifyReply, secure: boolean): void {
  const secureAttribute = secure ? "; Secure" : "";
  reply.header(
    "Set-Cookie",
    `${SESSION_COOKIE}=; HttpOnly; SameSite=Lax; Path=/; Max-Age=0${secureAttribute}`,
  );
}

export function optionalUserId(app: FastifyInstance, request: FastifyRequest): string | null {
  const token = getToken(request);
  if (!token) return null;
  try {
    const claims: unknown = app.jwt.verify(token);
    if (isRecord(claims) && typeof claims.sub === "string") {
      return claims.sub;
    }
  } catch {
    return null;
  }
  return null;
}

export async function authenticatedAdmin(
  app: FastifyInstance,
  db: AccountDatabase,
  request: FastifyRequest,
  reply: FastifyReply,
): Promise<DatabaseRow | null> {
  const user = await authenticatedUser(app, db, request, reply);
  if (!user) return null;
  if (user.role !== "admin") {
    reply.code(403).send({ error: "Administrator access required" });
    return null;
  }
  return user;
}

export async function authenticatedUser(
  app: FastifyInstance,
  db: AccountDatabase,
  request: FastifyRequest,
  reply: FastifyReply,
): Promise<DatabaseRow | null> {
  const token = getToken(request);
  if (!token) {
    reply.code(401).send({ error: "Authentication required" });
    return null;
  }

  let claims: unknown;
  try {
    claims = app.jwt.verify(token);
  } catch {
    reply.code(401).send({ error: "Invalid or expired session" });
    return null;
  }

  if (!isRecord(claims) || typeof claims.sub !== "string") {
    reply.code(401).send({ error: "Invalid or expired session" });
    return null;
  }
  const result = await db.query(
    `${PROFILE_QUERY} WHERE u.user_id = $1 AND u.is_active = true`,
    [claims.sub],
  );
  const row = result.rows[0];
  if (!row) {
    reply.code(401).send({ error: "Invalid or expired session" });
    return null;
  }
  return row;
}

function databaseErrorCode(error: unknown): string | null {
  return isRecord(error) && typeof error.code === "string" ? error.code : null;
}

function adminCodeMatches(provided: string | undefined, configured: string | undefined): boolean {
  if (!provided || !configured) return false;
  const providedBytes = Buffer.from(provided);
  const configuredBytes = Buffer.from(configured);
  return providedBytes.length === configuredBytes.length && timingSafeEqual(providedBytes, configuredBytes);
}

class InvalidProfileReferenceError extends Error {}

export function registerAccountRoutes(
  app: FastifyInstance,
  db: AccountDatabase,
  options: { adminRegistrationCode?: string; secureCookies: boolean },
): void {
  app.get("/departments", async () => {
    const result = await db.query(
      "SELECT department_id, name, code, description FROM departments WHERE is_active = true ORDER BY name",
    );
    return result.rows;
  });

  app.get("/programmes", async (request, reply) => {
  const parsed = z.object({
    department_id: z.string().uuid(),
  }).safeParse(request.query);

  if (!parsed.success) {
    return reply.code(400).send({ error: "Valid department_id is required" });
  }

  const result = await db.query(
    `SELECT programme_id, department_id, name, level
     FROM programmes
     WHERE department_id = $1
     ORDER BY name`,
    [parsed.data.department_id],
  );

  return result.rows;
});

  app.get("/topics", async () => {
    const result = await db.query(
      "SELECT topic_id, name, description FROM topics ORDER BY name",
    );
    return result.rows;
  });

  app.post("/auth/register", async (request, reply) => {
    const parsed = RegisterSchema.safeParse(request.body);
    if (!parsed.success) {
      return reply.code(400).send({ error: "Invalid registration details", details: parsed.error.issues });
    }
    const input = parsed.data;
    if (
      input.role === "admin"
      && !adminCodeMatches(input.admin_registration_code, options.adminRegistrationCode)
    ) {
      return reply.code(403).send({ error: "Admin registration is not authorized" });
    }
    if (input.department_id) {
  const department = await db.query(
    "SELECT department_id FROM departments WHERE department_id = $1 AND is_active = true",
    [input.department_id],
  );
  if (!department.rows[0]) {
    return reply.code(400).send({ error: "Selected school does not exist or is inactive" });
  }
}

if (input.programme_id) {
  const programme = await db.query(
    "SELECT programme_id FROM programmes WHERE programme_id = $1 AND department_id = $2",
    [input.programme_id, input.department_id],
  );
  if (!input.department_id || !programme.rows[0]) {
    return reply.code(400).send({ error: "Selected programme does not belong to the selected school" });
  }
}

    const passwordHash = await hashPassword(input.password);
    let inserted: QueryResult;
    try {
      inserted = await db.query(
        `INSERT INTO users (
   email, password_hash, role, department_id, programme_id, full_name, bio,
   profile_image_url, personal_website, publication_url, research_interests_text
 ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11)
 RETURNING user_id`,
        [
  input.email,
  passwordHash,
  input.role,
  input.department_id ?? null,
  input.programme_id ?? null,
  input.full_name,
  input.bio ?? null,
  input.profile_image_url ?? null,
  input.personal_website ?? null,
  input.publication_url ?? null,
  input.research_interests_text ?? null,
],
      );
    } catch (error) {
      if (databaseErrorCode(error) === "23505") {
        return reply.code(409).send({ error: "An account with this email already exists" });
      }
      throw error;
    }

    const userId = inserted.rows[0]?.user_id;
    if (typeof userId !== "string") {
      throw new Error("Account creation did not return a user ID");
    }
    const profileResult = await db.query(
      `${PROFILE_QUERY} WHERE u.user_id = $1 AND u.is_active = true`,
      [userId],
    );
    const profile = profileResult.rows[0];
    if (!profile) {
      throw new Error("Account profile was not available after registration");
    }
    const token = app.jwt.sign({ sub: userId, role: input.role });
    setSessionCookie(reply, token, options.secureCookies);
    return reply.code(201).send({ user: toProfile(profile, true) });
  });

  app.post("/auth/login", async (request, reply) => {
    const parsed = z.object({
      email: z.string().trim().email().max(255).transform((value) => value.toLowerCase()),
      password: z.string().min(1).max(128),
    }).strict().safeParse(request.body);
    if (!parsed.success) {
      return reply.code(400).send({ error: "Invalid login details" });
    }

    const result = await db.query(
      `SELECT user_id, password_hash, role
       FROM users WHERE lower(email) = $1 AND is_active = true`,
      [parsed.data.email],
    );
    const row = result.rows[0];
    const passwordHash = typeof row?.password_hash === "string" ? row.password_hash : DUMMY_PASSWORD_HASH;
    const passwordMatches = await verifyPassword(parsed.data.password, passwordHash);
    if (!row || !passwordMatches || typeof row.user_id !== "string") {
      return reply.code(401).send({ error: "Email or password is incorrect" });
    }

    const profileResult = await db.query(
      `${PROFILE_QUERY} WHERE u.user_id = $1 AND u.is_active = true`,
      [row.user_id],
    );
    const profile = profileResult.rows[0];
    if (!profile) {
      return reply.code(401).send({ error: "Email or password is incorrect" });
    }
    const token = app.jwt.sign({ sub: row.user_id, role: toRole(row.role) });
    setSessionCookie(reply, token, options.secureCookies);
    return { user: toProfile(profile, true) };
  });

  app.post("/auth/logout", async (_request, reply) => {
    clearSessionCookie(reply, options.secureCookies);
    return reply.code(204).send();
  });

  app.get("/me", async (request, reply) => {
    const user = await authenticatedUser(app, db, request, reply);
    return user ? { user: toProfile(user, true) } : reply;
  });

  app.patch("/me", async (request, reply) => {
    const user = await authenticatedUser(app, db, request, reply);
    if (!user) return reply;

    const parsed = ProfileUpdateSchema.safeParse(request.body);
    if (!parsed.success || Object.keys(parsed.data ?? {}).length === 0) {
      return reply.code(400).send({
        error: "Invalid profile update",
        ...(parsed.success ? {} : { details: parsed.error.issues }),
      });
    }
    const input = parsed.data;
    const client = await db.connect();
    try {
      await client.query("BEGIN");
      if (input.department_id) {
  const department = await client.query(
    "SELECT department_id FROM departments WHERE department_id = $1 AND is_active = true",
    [input.department_id],
  );
  if (!department.rows[0]) {
    throw new InvalidProfileReferenceError("Selected school does not exist or is inactive");
  }
}

if (input.programme_id) {
  const programme = await client.query(
    `SELECT programme_id FROM programmes
     WHERE programme_id = $1 AND department_id = $2`,
    [input.programme_id, input.department_id],
  );

  if (!input.department_id || !programme.rows[0]) {
    throw new InvalidProfileReferenceError(
      "Selected programme does not belong to the selected school",
    );
  }
}
      const values: unknown[] = [user.user_id];
      const assignments: string[] = [];
      const fieldAssignments: Array<[keyof typeof input, string]> = [
        ["full_name", "full_name"],
        ["department_id", "department_id"],
        ["programme_id", "programme_id"],
        ["bio", "bio"],
        ["profile_image_url", "profile_image_url"],
        ["personal_website", "personal_website"],
        ["publication_url", "publication_url"],
        ["research_interests_text", "research_interests_text"],
      ];
      for (const [field, column] of fieldAssignments) {
        const value = input[field];
        if (value === undefined) continue;
        values.push(value);
        assignments.push(`${column} = $${values.length}`);
      }
      if (assignments.length > 0) {
        await client.query(
          `UPDATE users SET ${assignments.join(", ")} WHERE user_id = $1 AND is_active = true`,
          values,
        );
      }
      if (input.topic_ids !== undefined) {
        const validTopics = await client.query(
          "SELECT topic_id FROM topics WHERE topic_id = ANY($1::uuid[])",
          [input.topic_ids],
        );
        if (validTopics.rows.length !== input.topic_ids.length) {
          throw new InvalidProfileReferenceError("One or more selected topics do not exist");
        }
        await client.query("DELETE FROM user_interests WHERE user_id = $1", [user.user_id]);
        if (input.topic_ids.length > 0) {
          await client.query(
            `INSERT INTO user_interests (user_id, topic_id)
             SELECT $1, unnest($2::uuid[])`,
            [user.user_id, input.topic_ids],
          );
        }
      }
      await client.query("COMMIT");
    } catch (error) {
      await client.query("ROLLBACK");
      if (error instanceof InvalidProfileReferenceError) {
        return reply.code(400).send({ error: error.message });
      }
      throw error;
    } finally {
      client.release();
    }

    const updated = await db.query(
      `${PROFILE_QUERY} WHERE u.user_id = $1 AND u.is_active = true`,
      [user.user_id],
    );
    const updatedProfile = updated.rows[0];
    return updatedProfile ? { user: toProfile(updatedProfile, true) } : reply.code(404).send({ error: "Profile not found" });
  });

  app.get("/people", async (request, reply) => {
    const user = await authenticatedUser(app, db, request, reply);
    if (!user) return reply;
    const parsed = ListPeopleSchema.safeParse(request.query);
    if (!parsed.success) {
      return reply.code(400).send({ error: "Invalid people search", details: parsed.error.issues });
    }
    const { q, department_id: departmentId, limit, offset } = parsed.data;
    const result = await db.query(
      `SELECT u.user_id, u.email, u.role, u.department_id, d.name AS department_name,
              u.programme_id, p.name AS programme_name,
              u.full_name, u.bio, u.profile_image_url, u.personal_website,
              u.publication_url, u.research_interests_text, u.created_at,
              uf.follower_id IS NOT NULL AS is_following,
              COALESCE((
                SELECT json_agg(json_build_object('topic_id', t.topic_id, 'name', t.name) ORDER BY t.name)
                FROM user_interests ui JOIN topics t ON t.topic_id = ui.topic_id
                WHERE ui.user_id = u.user_id
              ), '[]'::json) AS interests
       FROM users u
       LEFT JOIN departments d ON d.department_id = u.department_id
       LEFT JOIN programmes p ON p.programme_id = u.programme_id
       LEFT JOIN user_follows uf ON uf.follower_id = $1 AND uf.followed_id = u.user_id
       WHERE u.is_active = true AND u.user_id <> $1
         AND ($2::uuid IS NULL OR u.department_id = $2)
         AND ($3::text = '' OR u.full_name ILIKE '%' || $3 || '%'
              OR d.name ILIKE '%' || $3 || '%'
              OR p.name ILIKE '%' || $3 || '%'
              OR u.research_interests_text ILIKE '%' || $3 || '%'
              OR u.search_vector @@ plainto_tsquery('english', $3))
       ORDER BY u.full_name
       LIMIT $4 OFFSET $5`,
      [user.user_id, departmentId ?? null, q, limit, offset],
    );
    return { people: result.rows.map((row) => ({ ...toProfile(row), is_following: row.is_following === true })) };
  });

  app.get("/people/:user_id", async (request, reply) => {
    const parsed = z.object({ user_id: z.string().uuid() }).safeParse(request.params);
    if (!parsed.success) return reply.code(400).send({ error: "Invalid member ID" });
    const viewerId = optionalUserId(app, request);
    const result = await db.query(
      `SELECT u.user_id, u.email, u.role,
              u.department_id, d.name AS department_name,
              u.programme_id, p.name AS programme_name,
              u.full_name, u.bio, u.profile_image_url, u.personal_website,
              u.publication_url, u.research_interests_text, u.created_at,
              ($2::uuid IS NOT NULL AND EXISTS (
                SELECT 1 FROM user_follows uf WHERE uf.follower_id = $2 AND uf.followed_id = u.user_id
              )) AS is_following,
              COALESCE((
                SELECT json_agg(json_build_object('topic_id', t.topic_id, 'name', t.name) ORDER BY t.name)
                FROM user_interests ui JOIN topics t ON t.topic_id = ui.topic_id
                WHERE ui.user_id = u.user_id
              ), '[]'::json) AS interests
       FROM users u
       LEFT JOIN departments d ON d.department_id = u.department_id
       LEFT JOIN programmes p ON p.programme_id = u.programme_id
       WHERE u.user_id = $1 AND u.is_active = true`,
      [parsed.data.user_id, viewerId],
    );
    const profile = result.rows[0];
    return profile
      ? { user: { ...toProfile(profile), is_following: profile.is_following === true } }
      : reply.code(404).send({ error: "Member not found" });
  });

  app.post("/people/:user_id/follow", async (request, reply) => {
    const follower = await authenticatedUser(app, db, request, reply);
    if (!follower) return reply;
    const parsed = z.object({ user_id: z.string().uuid() }).safeParse(request.params);
    if (!parsed.success) return reply.code(400).send({ error: "Invalid member ID" });
    if (parsed.data.user_id === follower.user_id) {
      return reply.code(400).send({ error: "You cannot follow your own account" });
    }
    const target = await db.query("SELECT user_id FROM users WHERE user_id = $1 AND is_active = true", [
      parsed.data.user_id,
    ]);
    if (!target.rows[0]) return reply.code(404).send({ error: "Member not found" });
    await db.query(
      "INSERT INTO user_follows (follower_id, followed_id) VALUES ($1, $2) ON CONFLICT DO NOTHING",
      [follower.user_id, parsed.data.user_id],
    );
    return reply.code(204).send();
  });

  app.delete("/people/:user_id/follow", async (request, reply) => {
    const follower = await authenticatedUser(app, db, request, reply);
    if (!follower) return reply;
    const parsed = z.object({ user_id: z.string().uuid() }).safeParse(request.params);
    if (!parsed.success) return reply.code(400).send({ error: "Invalid member ID" });
    await db.query("DELETE FROM user_follows WHERE follower_id = $1 AND followed_id = $2", [
      follower.user_id,
      parsed.data.user_id,
    ]);
    return reply.code(204).send();
  });

  app.post("/topics/:topic_id/follow", async (request, reply) => {
    const follower = await authenticatedUser(app, db, request, reply);
    if (!follower) return reply;
    const parsed = z.object({ topic_id: z.string().uuid() }).safeParse(request.params);
    if (!parsed.success) return reply.code(400).send({ error: "Invalid topic ID" });
    const topic = await db.query("SELECT topic_id FROM topics WHERE topic_id = $1", [parsed.data.topic_id]);
    if (!topic.rows[0]) return reply.code(404).send({ error: "Topic not found" });
    await db.query(
      "INSERT INTO topic_follows (user_id, topic_id) VALUES ($1, $2) ON CONFLICT DO NOTHING",
      [follower.user_id, parsed.data.topic_id],
    );
    return reply.code(204).send();
  });

  app.delete("/topics/:topic_id/follow", async (request, reply) => {
    const follower = await authenticatedUser(app, db, request, reply);
    if (!follower) return reply;
    const parsed = z.object({ topic_id: z.string().uuid() }).safeParse(request.params);
    if (!parsed.success) return reply.code(400).send({ error: "Invalid topic ID" });
    await db.query("DELETE FROM topic_follows WHERE user_id = $1 AND topic_id = $2", [
      follower.user_id,
      parsed.data.topic_id,
    ]);
    return reply.code(204).send();
  });

  app.get("/me/follows", async (request, reply) => {
    const user = await authenticatedUser(app, db, request, reply);
    if (!user) return reply;
    const [members, topics] = await Promise.all([
      db.query(
        `SELECT u.user_id, u.full_name, u.role, u.department_id, d.name AS department_name
         FROM user_follows f JOIN users u ON u.user_id = f.followed_id
         LEFT JOIN departments d ON d.department_id = u.department_id
         WHERE f.follower_id = $1 AND u.is_active = true ORDER BY u.full_name`,
        [user.user_id],
      ),
      db.query(
        `SELECT t.topic_id, t.name FROM topic_follows f JOIN topics t ON t.topic_id = f.topic_id
         WHERE f.user_id = $1 ORDER BY t.name`,
        [user.user_id],
      ),
    ]);
    return { members: members.rows, topics: topics.rows };
  });
}
