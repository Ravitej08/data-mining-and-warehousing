import assert from "node:assert/strict";
import { test } from "node:test";
import Fastify from "fastify";
import jwt from "@fastify/jwt";
import {
  hashPassword,
  registerAccountRoutes,
  verifyPassword,
  type AccountDatabase,
} from "./accounts.js";

const userId = "e9465667-16ad-41bd-b16a-21bec5057a6a";
const jwtSecret = "test-jwt-secret-with-at-least-thirty-two-characters";

class FakeDatabase implements AccountDatabase {
  private user: Record<string, unknown> | null = null;

  async query(sql: string, values: unknown[] = []) {
    if (sql.includes("INSERT INTO users")) {
      const [email, passwordHash, role, departmentId, fullName, bio, imageUrl, website, publicationUrl, interestsText] = values;
      this.user = {
        user_id: userId,
        email,
        password_hash: passwordHash,
        role,
        department_id: departmentId,
        department_name: null,
        full_name: fullName,
        bio,
        profile_image_url: imageUrl,
        personal_website: website,
        publication_url: publicationUrl,
        research_interests_text: interestsText,
        created_at: new Date("2026-01-01T00:00:00.000Z"),
        interests: [],
        is_active: true,
      };
      return { rows: [{ user_id: userId }] };
    }

    if (sql.includes("lower(email)")) {
      return this.user && this.user.email === values[0]
        ? { rows: [{ user_id: userId, password_hash: this.user.password_hash, role: this.user.role }] }
        : { rows: [] };
    }

    if (sql.includes("FROM users u")) {
      return this.user && this.user.user_id === values[0] && this.user.is_active
        ? { rows: [{ ...this.user }] }
        : { rows: [] };
    }

    return { rows: [] };
  }

  async connect() {
    return {
      query: async (sql: string, values?: unknown[]) => this.query(sql, values),
      release: () => undefined,
    };
  }
}

async function createApp(database: AccountDatabase = new FakeDatabase()) {
  const app = Fastify();
  app.register(jwt, { secret: jwtSecret, sign: { expiresIn: "12h" } });
  registerAccountRoutes(app, database, { secureCookies: false });
  await app.ready();
  return app;
}

test("password hashes are salted and verification rejects incorrect passwords", async () => {
  const firstHash = await hashPassword("correct horse battery staple");
  const secondHash = await hashPassword("correct horse battery staple");

  assert.notEqual(firstHash, secondHash);
  assert.equal(await verifyPassword("correct horse battery staple", firstHash), true);
  assert.equal(await verifyPassword("incorrect password", firstHash), false);
  assert.equal(await verifyPassword("anything", "invalid-hash"), false);
});

test("registration creates a session cookie and login exposes only the public profile", async (t) => {
  const database = new FakeDatabase();
  const app = await createApp(database);
  t.after(() => app.close());

  const anonymousProfile = await app.inject({ method: "GET", url: "/me" });
  assert.equal(anonymousProfile.statusCode, 401);

  const registration = await app.inject({
    method: "POST",
    url: "/auth/register",
    payload: {
      email: "  Researcher@Example.edu ",
      password: "correct horse battery staple",
      full_name: "Researcher Example",
      role: "researcher",
    },
  });
  assert.equal(registration.statusCode, 201);
  assert.equal(registration.json().user.email, "researcher@example.edu");
  assert.equal("password_hash" in registration.json().user, false);

  const setCookie = registration.headers["set-cookie"];
  assert.equal(typeof setCookie, "string");
  assert.match(setCookie as string, /HttpOnly/);
  const cookie = (setCookie as string).split(";")[0];

  const profile = await app.inject({ method: "GET", url: "/me", headers: { cookie } });
  assert.equal(profile.statusCode, 200);
  assert.equal(profile.json().user.user_id, userId);

  const publicProfile = await app.inject({ method: "GET", url: `/people/${userId}` });
  assert.equal(publicProfile.statusCode, 200);
  assert.equal("email" in publicProfile.json().user, false);

  const login = await app.inject({
    method: "POST",
    url: "/auth/login",
    payload: { email: "RESEARCHER@example.edu", password: "correct horse battery staple" },
  });
  assert.equal(login.statusCode, 200);
  assert.equal(login.json().user.role, "researcher");

  const rejectedLogin = await app.inject({
    method: "POST",
    url: "/auth/login",
    payload: { email: "researcher@example.edu", password: "wrong password" },
  });
  assert.equal(rejectedLogin.statusCode, 401);
});

test("admin registration requires the configured bootstrap code", async (t) => {
  const app = await createApp();
  t.after(() => app.close());

  const response = await app.inject({
    method: "POST",
    url: "/auth/register",
    payload: {
      email: "admin@example.edu",
      password: "correct horse battery staple",
      full_name: "Admin Example",
      role: "admin",
    },
  });
  assert.equal(response.statusCode, 403);
});
