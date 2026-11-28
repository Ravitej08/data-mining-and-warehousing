import assert from "node:assert/strict";
import { test } from "node:test";
import Fastify from "fastify";
import jwt from "@fastify/jwt";
import {
  type AccountDatabase,
  type DatabaseRow,
} from "./accounts.js";
import { registerLibraryRoutes } from "./library.js";

const userId = "e9465667-16ad-41bd-b16a-21bec5057a6a";
const jwtSecret = "library-test-jwt-secret-with-at-least-thirty-two-characters";

class FakeDatabase implements AccountDatabase {
  async query(sql: string) {
    if (sql.includes("WHERE u.user_id = $1")) {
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
    throw new Error("Invalid-reference tests must not start a database transaction");
  }
}

async function createApp() {
  const app = Fastify();
  app.register(jwt, { secret: jwtSecret });
  registerLibraryRoutes(app, new FakeDatabase());
  await app.ready();
  return app;
}

test("the public catalogue is available while personal saves require sign-in", async (t) => {
  const app = await createApp();
  t.after(() => app.close());

  const catalogue = await app.inject({ method: "GET", url: "/library/items" });
  assert.equal(catalogue.statusCode, 200);
  assert.deepEqual(catalogue.json().items, []);

  const saves = await app.inject({ method: "GET", url: "/library/saves" });
  assert.equal(saves.statusCode, 401);
});

test("saving requires exactly one supported research identifier", async (t) => {
  const app = await createApp();
  t.after(() => app.close());
  const token = app.jwt.sign({ sub: userId });

  const response = await app.inject({
    method: "POST",
    url: "/library/saves",
    headers: { authorization: `Bearer ${token}` },
    payload: {
      item_id: "46ee5dc6-7d7a-4bf8-ac0f-0613e329a713",
      url: "https://example.edu/paper",
    },
  });
  assert.equal(response.statusCode, 400);
});

test("saving rejects malformed DOI and arXiv identifiers before database writes", async (t) => {
  const app = await createApp();
  t.after(() => app.close());
  const token = app.jwt.sign({ sub: userId });

  for (const identifier of [{ doi: "not-a-doi" }, { arxiv_id: "not-an-arxiv-id" }]) {
    const response = await app.inject({
      method: "POST",
      url: "/library/saves",
      headers: { authorization: `Bearer ${token}` },
      payload: { ...identifier, title: "Test paper" },
    });
    assert.equal(response.statusCode, 400);
    assert.match(response.json().error, /valid/);
  }
});

test("saving rejects non-HTTP reference URLs before database writes", async (t) => {
  const app = await createApp();
  t.after(() => app.close());
  const token = app.jwt.sign({ sub: userId });

  const response = await app.inject({
    method: "POST",
    url: "/library/saves",
    headers: { authorization: `Bearer ${token}` },
    payload: { url: "javascript:alert(1)", title: "Unsafe reference" },
  });
  assert.equal(response.statusCode, 400);
});
