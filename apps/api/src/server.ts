import Fastify from "fastify";

const port = Number(process.env.API_PORT ?? 4000);
const host = "0.0.0.0";
const app = Fastify();

app.get("/health", async () => ({ status: "ok" }));

await app.listen({ host, port });
