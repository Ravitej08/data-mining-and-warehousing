import assert from "node:assert/strict";
import { test } from "node:test";
import Fastify from "fastify";
import jwt from "@fastify/jwt";
import {
  type AccountDatabase,
  type DatabaseRow,
} from "./accounts.js";
import { registerDiscussionRoutes } from "./discussions.js";

const userId = "e9465667-16ad-41bd-b16a-21bec5057a6a";
const jwtSecret = "discussion-test-jwt-secret-with-at-least-thirty-two-characters";

class FakeDatabase implements AccountDatabase {
  async query(sql: string) {
    if (sql.includes("FROM users u")) {
      return {
        rows: [{
          user_id: userId,
          email: "member@example.edu",
          role: "student",
          department_id: null,
          department_name: null,
          full_name: "Test Member",
          bio: null,
          profile_image_url: null,
          personal_website: null,
          publication_url: null,
          research_interests_text: null,
          created_at: new Date("2026-01-01T00:00:00.000Z"),
          interests: [],
        } satisfies DatabaseRow],
      };
    }
    return { rows: [] };
  }

  async connect(): Promise<Awaited<ReturnType<AccountDatabase["connect"]>>> {
    throw new Error("The invalid-request tests must not start a database transaction");
  }
}

async function createApp() {
  const app = Fastify();
  app.register(jwt, { secret: jwtSecret });
  registerDiscussionRoutes(app, new FakeDatabase());
  await app.ready();
  return app;
}

test("discussion feed requires a signed-in member", async (t) => {
  const app = await createApp();
  t.after(() => app.close());

  const response = await app.inject({ method: "GET", url: "/posts" });
  assert.equal(response.statusCode, 401);
});

test("post validation rejects non-HTTP attachment links before writing", async (t) => {
  const app = await createApp();
  t.after(() => app.close());
  const token = app.jwt.sign({ sub: userId });

  const response = await app.inject({
    method: "POST",
    url: "/posts",
    headers: { authorization: `Bearer ${token}` },
    payload: {
      content: "A question about this research.",
      links: [{ url: "javascript:alert(1)" }],
    },
  });
  assert.equal(response.statusCode, 400);
  assert.equal(response.json().error, "Invalid discussion post");
});

test("post validation rejects duplicate topic and paper references", async (t) => {
  const app = await createApp();
  t.after(() => app.close());
  const token = app.jwt.sign({ sub: userId });
  const id = "46ee5dc6-7d7a-4bf8-ac0f-0613e329a713";

  const response = await app.inject({
    method: "POST",
    url: "/posts",
    headers: { authorization: `Bearer ${token}` },
    payload: {
      content: "A question about this research.",
      topic_ids: [id, id],
      item_ids: [id, id],
    },
  });
  assert.equal(response.statusCode, 400);
  assert.equal(response.json().error, "Invalid discussion post");
});
