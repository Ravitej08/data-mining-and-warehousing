import Fastify from "fastify";
import { z } from "zod";

const port = Number(process.env.API_PORT ?? 4000);
const host = "0.0.0.0";
const app = Fastify();
const dataMlServiceUrl = (process.env.DATA_ML_SERVICE_URL ?? "http://localhost:8000").replace(/\/$/, "");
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

app.get("/health", async () => ({ status: "ok" }));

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

await app.listen({ host, port });
