
import Fastify, { type FastifyReply } from "fastify";
import { hashPassword, authenticatedAdmin, authenticatedUser, registerAccountRoutes, type AccountDatabase } from "./accounts.js";
import { z } from "zod";

import jwt from "@fastify/jwt";
import { Pool } from "pg";
import { bootstrapAdmin } from "./bootstrap_admin.js";
import { registerDiscussionRoutes } from "./discussions.js";
import { registerLibraryRoutes } from "./library.js";

const port = Number(process.env.API_PORT ?? 4000);
const host = "0.0.0.0";
const app = Fastify();
const dataMlServiceUrl = (process.env.DATA_ML_SERVICE_URL ?? "http://localhost:8000").replace(/\/$/, "");
const jwtSecret = process.env.JWT_SECRET;

if (!jwtSecret || jwtSecret.length < 32) {
  throw new Error("JWT_SECRET must be configured with at least 32 characters");
}

const postgresPassword = process.env.POSTGRES_PASSWORD;
if (!postgresPassword) {
  throw new Error("POSTGRES_PASSWORD must be configured");
}

const pool = new Pool({
  host: process.env.POSTGRES_HOST ?? "localhost",
  port: Number(process.env.POSTGRES_PORT ?? 5432),
  database: process.env.POSTGRES_DB ?? "chanakya_research",
  user: process.env.POSTGRES_USER ?? "chanakya",
  password: postgresPassword,
});

const queryAccountDatabase = async (
  target: Pick<Pool, "query">,
  sql: string,
  values: unknown[] = [],
) => {
  const result = await target.query<Record<string, unknown>, unknown[]>(sql, values);
  return { rows: result.rows };
};

const accountDatabase: AccountDatabase = {
  query: (sql, values) => queryAccountDatabase(pool, sql, values),
  connect: async () => {
    const client = await pool.connect();
    return {
      query: (sql, values) => queryAccountDatabase(client, sql, values),
      release: () => client.release(),
    };
  },
};

app.register(jwt, { secret: jwtSecret, sign: { expiresIn: "12h" } });

app.addHook("onClose", async () => {
  await pool.end();
});

const SearchRequestSchema = z.object({
  query: z.string().trim().min(1).max(500),
  mode: z.enum(["keyword", "semantic", "hybrid"]).default("hybrid"),
  limit: z.number().int().min(1).max(50).default(10),
  offset: z.number().int().min(0).max(1000).default(0),
  weights: z.object({
    keyword: z.number().min(0).max(1).default(0.4),
    semantic: z.number().min(0).max(1).default(0.4),
    exact: z.number().min(0).max(1).default(0.15),
    metadata: z.number().min(0).max(1).default(0.05),
  }).optional(),
}).strict();

const PeriodQuerySchema = z.object({
  period: z.enum(["7d", "30d", "90d"]).default("7d"),
}).strict();

const AssistantAskSchema = z.object({
  question: z.string().trim().min(1).max(500),
}).strict();

const AssistantSummarySchema = z.object({
  item_id: z.string().uuid(),
}).strict();

const AssistantCompareSchema = z.object({
  item_ids: z.array(z.string().uuid()).min(2).max(4),
}).strict().refine((value) => new Set(value.item_ids).size === value.item_ids.length, {
  message: "Paper IDs must be unique",
});

const IngestionRefreshSchema = z.object({
  include_external: z.boolean().default(false),
  include_rss: z.boolean().default(true),
  limit_per_source: z.number().int().min(1).max(200).default(25),
}).strict();

const RecommendationQuerySchema = z.object({
  limit: z.coerce.number().int().min(1).max(25).default(10),
}).strict();

const AnalyticsQuerySchema = z.object({
  start_date: z.string().regex(/^\d{4}-\d{2}-\d{2}$/).optional(),
  end_date: z.string().regex(/^\d{4}-\d{2}-\d{2}$/).optional(),
  department_id: z.string().uuid().optional(),
  topic_id: z.string().uuid().optional(),
  user_id: z.string().uuid().optional(),
  source: z.string().trim().min(1).max(200).optional(),
}).strict();

const AnalyticsDrilldownQuerySchema = AnalyticsQuerySchema.extend({
  level: z.enum(["university", "department", "topic", "member"]).default("university"),
}).strict();

async function proxyAssistant(
  path: string,
  body: object,
  reply: FastifyReply,
): Promise<unknown> {
  try {
    const response = await fetch(`${dataMlServiceUrl}${path}`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(body),
      signal: AbortSignal.timeout(90_000),
    });
    const payload: unknown = await response.json();
    return reply.code(response.status).send(payload);
  } catch (error) {
    app.log.error({ err: error }, "Research assistant service request failed");
    return reply.code(502).send({ error: "Research assistant service is unavailable" });
  }
}

async function proxyAnalytics(
  path: string,
  reply: FastifyReply,
  method: "GET" | "POST" = "GET",
  query?: Record<string, string | undefined>,
): Promise<unknown> {
  try {
    const url = new URL(`${dataMlServiceUrl}${path}`);

    for (const [key, value] of Object.entries(query ?? {})) {
      if (value !== undefined) {
        url.searchParams.set(key, value);
      }
    }

    const response = await fetch(url, {
      method,
      signal: AbortSignal.timeout(120_000),
    });

    const payload: unknown = await response.json();
    return reply.code(response.status).send(payload);
  } catch (error) {
    app.log.error({ err: error, path }, "Analytics service request failed");
    return reply.code(502).send({ error: "Analytics service is unavailable" });
  }
}

app.get("/health", async () => {
  await pool.query("SELECT 1");
  return { status: "ok" };
});

registerAccountRoutes(app, accountDatabase, {
  adminRegistrationCode: process.env.ADMIN_REGISTRATION_CODE,
  secureCookies: process.env.NODE_ENV === "production",
});

registerDiscussionRoutes(app, accountDatabase);
registerLibraryRoutes(app, accountDatabase);

app.get("/ingestion/status", async (request, reply) => {
  const admin = await authenticatedAdmin(app, accountDatabase, request, reply);
  if (!admin) return;

  try {
    const response = await fetch(`${dataMlServiceUrl}/ingestion/status`, {
      signal: AbortSignal.timeout(15_000),
    });
    const payload: unknown = await response.json();
    return reply.code(response.status).send(payload);
  } catch (error) {
    app.log.error({ err: error }, "Ingestion status service request failed");
    return reply.code(502).send({ error: "Ingestion status service is unavailable" });
  }
});

app.post("/ingestion/refresh", async (request, reply) => {
  const admin = await authenticatedAdmin(app, accountDatabase, request, reply);
  if (!admin) return;

  const parsed = IngestionRefreshSchema.safeParse(request.body ?? {});
  if (!parsed.success) {
    return reply.code(400).send({ error: "Invalid ingestion refresh request" });
  }

  const headers: Record<string, string> = { "content-type": "application/json" };
  if (typeof request.headers.cookie === "string") headers.cookie = request.headers.cookie;
  if (typeof request.headers.authorization === "string") headers.authorization = request.headers.authorization;

  try {
    const response = await fetch(`${dataMlServiceUrl}/ingestion/refresh`, {
      method: "POST",
      headers,
      body: JSON.stringify(parsed.data),
      signal: AbortSignal.timeout(300_000),
    });
    const payload: unknown = await response.json();
    return reply.code(response.status).send(payload);
  } catch (error) {
    app.log.error({ err: error }, "Ingestion refresh service request failed");
    return reply.code(502).send({ error: "Ingestion refresh service is unavailable" });
  }
});

app.get("/trends", async (request, reply) => {
  const parsed = PeriodQuerySchema.safeParse(request.query);
  if (!parsed.success) {
    return reply.code(400).send({ error: "Invalid trend period" });
  }

  try {
    const response = await fetch(
      `${dataMlServiceUrl}/trends?period=${encodeURIComponent(parsed.data.period)}`,
      { signal: AbortSignal.timeout(30_000) },
    );
    const payload: unknown = await response.json();
    return reply.code(response.status).send(payload);
  } catch (error) {
    app.log.error({ err: error }, "Research trends service request failed");
    return reply.code(502).send({ error: "Research trends service is unavailable" });
  }
});

app.get("/monitoring", async (request, reply) => {
  const admin = await authenticatedAdmin(app, accountDatabase, request, reply);
  if (!admin) return;

  const parsed = PeriodQuerySchema.safeParse(request.query);
  if (!parsed.success) {
    return reply.code(400).send({ error: "Invalid monitoring period" });
  }

  try {
    const response = await fetch(
      `${dataMlServiceUrl}/monitoring?period=${encodeURIComponent(parsed.data.period)}`,
      { signal: AbortSignal.timeout(30_000) },
    );
    const payload: unknown = await response.json();
    return reply.code(response.status).send(payload);
  } catch (error) {
    app.log.error({ err: error }, "Activity monitoring service request failed");
    return reply.code(502).send({ error: "Activity monitoring service is unavailable" });
  }
});

/* Admin analytics endpoints */

app.get("/analytics/overview", async (request, reply) => {
  const admin = await authenticatedAdmin(app, accountDatabase, request, reply);
  if (!admin) return;

  const parsed = AnalyticsQuerySchema.safeParse(request.query);
  if (!parsed.success) {
    return reply.code(400).send({
      error: "Invalid analytics filters",
      details: parsed.error.issues,
    });
  }

  return proxyAnalytics("/analytics/overview", reply, "GET", parsed.data);
});

app.get("/analytics/drilldown", async (request, reply) => {
  const admin = await authenticatedAdmin(app, accountDatabase, request, reply);
  if (!admin) return;

  const parsed = AnalyticsDrilldownQuerySchema.safeParse(request.query);
  if (!parsed.success) {
    return reply.code(400).send({
      error: "Invalid analytics drill-down filters",
      details: parsed.error.issues,
    });
  }

  return proxyAnalytics("/analytics/drilldown", reply, "GET", parsed.data);
});

app.get("/analytics/reconcile", async (request, reply) => {
  const admin = await authenticatedAdmin(app, accountDatabase, request, reply);
  if (!admin) return;

  return proxyAnalytics("/analytics/reconcile", reply);
});

app.post("/analytics/refresh", async (request, reply) => {
  const admin = await authenticatedAdmin(app, accountDatabase, request, reply);
  if (!admin) return;

  return proxyAnalytics("/analytics/refresh", reply, "POST");
});

/* Research search */

app.post("/search", async (request, reply) => {
  const parsed = SearchRequestSchema.safeParse(request.body);
  if (!parsed.success) {
    return reply.code(400).send({
      error: "Invalid search request",
      details: parsed.error.issues,
    });
  }

  try {
    const response = await fetch(`${dataMlServiceUrl}/search`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(parsed.data),
      signal: AbortSignal.timeout(120_000),
    });
    const payload: unknown = await response.json();
    return reply.code(response.status).send(payload);
  } catch (error) {
    app.log.error({ err: error }, "Research search service request failed");
    return reply.code(502).send({ error: "Research search service is unavailable" });
  }
});

app.get("/recommendations", async (request, reply) => {
  const member = await authenticatedUser(app, accountDatabase, request, reply);
  if (!member) return;

  const parsed = RecommendationQuerySchema.safeParse(request.query);
  if (!parsed.success) {
    return reply.code(400).send({ error: "Invalid recommendation request" });
  }

  const url = new URL(`${dataMlServiceUrl}/recommendations`);
  url.searchParams.set("limit", String(parsed.data.limit));
  const headers: Record<string, string> = {};
  if (typeof request.headers.cookie === "string") headers.cookie = request.headers.cookie;
  if (typeof request.headers.authorization === "string") headers.authorization = request.headers.authorization;

  try {
    const response = await fetch(url, {
      headers,
      signal: AbortSignal.timeout(120_000),
    });
    const payload: unknown = await response.json();
    return reply.code(response.status).send(payload);
  } catch (error) {
    app.log.error({ err: error }, "Recommendation service request failed");
    return reply.code(502).send({ error: "Recommendation service is unavailable" });
  }
});

/* Research assistant */

app.post("/assistant/ask", async (request, reply) => {
  const parsed = AssistantAskSchema.safeParse(request.body);
  if (!parsed.success) {
    return reply.code(400).send({
      error: "Invalid assistant question",
      details: parsed.error.issues,
    });
  }
  return proxyAssistant("/assistant/ask", parsed.data, reply);
});

app.post("/assistant/summarize", async (request, reply) => {
  const parsed = AssistantSummarySchema.safeParse(request.body);
  if (!parsed.success) {
    return reply.code(400).send({
      error: "Invalid paper summary request",
      details: parsed.error.issues,
    });
  }
  return proxyAssistant("/assistant/summarize", parsed.data, reply);
});

app.post("/assistant/compare", async (request, reply) => {
  const parsed = AssistantCompareSchema.safeParse(request.body);
  if (!parsed.success) {
    return reply.code(400).send({
      error: "Invalid paper comparison request",
      details: parsed.error.issues,
    });
  }
  return proxyAssistant("/assistant/compare", parsed.data, reply);
});

await bootstrapAdmin(accountDatabase, app.log);
await app.listen({ host, port });
