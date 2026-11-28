import assert from "node:assert/strict";
import { test } from "node:test";
import Fastify from "fastify";
import jwt from "@fastify/jwt";
import { authenticatedAdmin } from "./accounts.js";
import { bootstrapAdmin } from "./bootstrap_admin.js";

const originalEmail = process.env.BOOTSTRAP_ADMIN_EMAIL;
const originalPassword = process.env.BOOTSTRAP_ADMIN_PASSWORD;

function restoreBootstrapEnvironment(): void {
  if (originalEmail === undefined) delete process.env.BOOTSTRAP_ADMIN_EMAIL;
  else process.env.BOOTSTRAP_ADMIN_EMAIL = originalEmail;
  if (originalPassword === undefined) delete process.env.BOOTSTRAP_ADMIN_PASSWORD;
  else process.env.BOOTSTRAP_ADMIN_PASSWORD = originalPassword;
}

test("bootstrapAdmin skips when bootstrap settings are absent", async () => {
  delete process.env.BOOTSTRAP_ADMIN_EMAIL;
  delete process.env.BOOTSTRAP_ADMIN_PASSWORD;
  let queryCount = 0;
  try {
    const created = await bootstrapAdmin({
      query: async () => {
        queryCount += 1;
        return { rows: [] };
      },
    });
    assert.equal(created, false);
    assert.equal(queryCount, 0);
  } finally {
    restoreBootstrapEnvironment();
  }
});

test("bootstrapAdmin inserts one administrator when configured and absent", async () => {
  process.env.BOOTSTRAP_ADMIN_EMAIL = "admin@example.invalid";
  process.env.BOOTSTRAP_ADMIN_PASSWORD = "test-only-bootstrap-password";
  const statements: string[] = [];
  try {
    const created = await bootstrapAdmin({
      query: async (sql) => {
        statements.push(sql);
        return { rows: [] };
      },
    });
    assert.equal(created, true);
    assert.equal(statements.length, 2);
    assert.match(statements[0], /SELECT user_id, role FROM users/);
    assert.match(statements[1], /INSERT INTO users/);
  } finally {
    restoreBootstrapEnvironment();
  }
});

test("authenticatedAdmin rejects anonymous and non-admin sessions", async (t) => {
  const app = Fastify();
  await app.register(jwt, { secret: "test-only-jwt-secret-with-more-than-32-characters" });
  t.after(() => app.close());

  const database = {
    query: async (_sql: string, params?: unknown[]) => {
      const userId = params?.[0];
      if (userId === "student-1") {
        return { rows: [{ user_id: userId, role: "student", is_active: true }] };
      }
      if (userId === "admin-1") {
        return { rows: [{ user_id: userId, role: "admin", is_active: true }] };
      }
      return { rows: [] };
    },
    connect: async () => ({
      query: async () => ({ rows: [] }),
      release: () => undefined,
    }),
  };

  app.get("/admin-only", async (request, reply) => {
    const admin = await authenticatedAdmin(app, database, request, reply);
    if (!admin) return;
    return { ok: true };
  });

  const anonymous = await app.inject({ method: "GET", url: "/admin-only" });
  assert.equal(anonymous.statusCode, 401);

  const studentToken = app.jwt.sign({ sub: "student-1", role: "student" });
  const forbidden = await app.inject({
    method: "GET",
    url: "/admin-only",
    headers: { authorization: `Bearer ${studentToken}` },
  });
  assert.equal(forbidden.statusCode, 403);

  const adminToken = app.jwt.sign({ sub: "admin-1", role: "admin" });
  const allowed = await app.inject({
    method: "GET",
    url: "/admin-only",
    headers: { authorization: `Bearer ${adminToken}` },
  });
  assert.equal(allowed.statusCode, 200);
  assert.deepEqual(allowed.json(), { ok: true });
});
