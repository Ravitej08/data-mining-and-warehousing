import type { FastifyBaseLogger } from "fastify";
import { hashPassword } from "./accounts.js";

interface QueryResult {
  rows: Array<Record<string, unknown>>;
}

interface BootstrapDatabase {
  query(text: string, params?: unknown[]): Promise<QueryResult>;
}

export async function bootstrapAdmin(
  db: BootstrapDatabase,
  logger?: FastifyBaseLogger,
): Promise<boolean> {
  const email = process.env.BOOTSTRAP_ADMIN_EMAIL?.trim().toLowerCase();
  const password = process.env.BOOTSTRAP_ADMIN_PASSWORD;

  if (!email || !password) {
    return false;
  }

  if (password.length < 8) {
    logger?.warn("BOOTSTRAP_ADMIN_PASSWORD is shorter than 8 characters; skipping admin bootstrap.");
    return false;
  }

  const existing = await db.query(
    "SELECT user_id, role FROM users WHERE LOWER(email) = $1",
    [email],
  );

  if (existing.rows[0]) {
    return false;
  }

  const passwordHash = await hashPassword(password);
  await db.query(
    `INSERT INTO users (email, password_hash, role, full_name, is_active, is_synthetic)
     VALUES ($1, $2, 'admin', 'System Administrator', true, false)
     ON CONFLICT (email) DO NOTHING`,
    [email, passwordHash],
  );

  logger?.info({ email }, "Bootstrapped initial administrator account.");
  return true;
}
