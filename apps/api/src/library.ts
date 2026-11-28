import type { FastifyInstance, FastifyReply, FastifyRequest } from "fastify";
import { z } from "zod";
import {
  authenticatedUser,
  optionalUserId,
  type AccountDatabase,
  type DatabaseRow,
} from "./accounts.js";

type DbClient = Awaited<ReturnType<AccountDatabase["connect"]>>;
type Queryable = Pick<AccountDatabase, "query">;

const IdentifierSchema = z.object({
  item_id: z.string().uuid().optional(),
  doi: z.string().trim().min(1).max(255).optional(),
  arxiv_id: z.string().trim().min(1).max(100).optional(),
  url: z.string().trim().url().max(2048).optional(),
  title: z.string().trim().min(1).max(500).optional(),
  collection_id: z.string().uuid().nullable().optional(),
  private_note: z.string().trim().max(2000).nullable().optional(),
}).strict().refine(
  (value) => [value.item_id, value.doi, value.arxiv_id, value.url].filter(Boolean).length === 1,
  { message: "Provide exactly one paper ID, DOI, arXiv ID, or URL" },
);

const SaveUpdateSchema = z.object({
  collection_id: z.string().uuid().nullable().optional(),
  private_note: z.string().trim().max(2000).nullable().optional(),
}).strict().refine((value) => value.collection_id !== undefined || value.private_note !== undefined, {
  message: "Provide a collection or private note to update",
});

const CollectionSchema = z.object({
  name: z.string().trim().min(1).max(150),
  description: z.string().trim().max(2000).nullable().optional(),
  is_private: z.boolean().default(true),
}).strict();

const CollectionUpdateSchema = z.object({
  name: z.string().trim().min(1).max(150).optional(),
  description: z.string().trim().max(2000).nullable().optional(),
  is_private: z.boolean().optional(),
}).strict().refine((value) => Object.keys(value).length > 0, {
  message: "Provide at least one collection field to update",
});

const ItemParamsSchema = z.object({ item_id: z.string().uuid() }).strict();
const CollectionParamsSchema = z.object({ collection_id: z.string().uuid() }).strict();
const ListSchema = z.object({
  q: z.string().trim().max(200).default(""),
  limit: z.coerce.number().int().min(1).max(50).default(20),
  offset: z.coerce.number().int().min(0).max(1000).default(0),
}).strict();
const SavedListSchema = ListSchema.extend({
  collection_id: z.string().uuid().optional(),
}).strict();

class InvalidLibraryReferenceError extends Error {
  constructor(message: string, readonly statusCode: 400 | 404 = 400) {
    super(message);
  }
}

async function transaction<T>(
  db: AccountDatabase,
  operation: (client: DbClient) => Promise<T>,
): Promise<T> {
  const client = await db.connect();
  try {
    await client.query("BEGIN");
    const result = await operation(client);
    await client.query("COMMIT");
    return result;
  } catch (error) {
    await client.query("ROLLBACK");
    throw error;
  } finally {
    client.release();
  }
}

function normalizeDoi(value: string): string {
  return value.trim()
    .replace(/^https?:\/\/(?:dx\.)?doi\.org\//i, "")
    .replace(/^doi:\s*/i, "")
    .toLowerCase();
}

function normalizeArxivId(value: string): string {
  return value.trim()
    .replace(/^https?:\/\/arxiv\.org\/(?:abs|pdf)\//i, "")
    .replace(/^arxiv:\s*/i, "")
    .replace(/v\d+$/i, "")
    .toLowerCase();
}

function normalizeUrl(value: string): URL {
  const url = new URL(value);
  if (url.protocol !== "http:" && url.protocol !== "https:") {
    throw new InvalidLibraryReferenceError("Only HTTP and HTTPS links are supported");
  }
  url.hash = "";
  return url;
}

type ItemReference =
  | { item_id: string }
  | { doi: string }
  | { arxiv_id: string }
  | { canonical_url: string };

function referenceFromInput(input: z.infer<typeof IdentifierSchema>): {
  reference: ItemReference;
  itemType: "paper" | "link";
  canonicalUrl: string | null;
} {
  if (input.item_id) {
    return { reference: { item_id: input.item_id }, itemType: "paper", canonicalUrl: null };
  }
  if (input.doi) {
    const doi = normalizeDoi(input.doi);
    if (!/^10\.\d{4,9}\/\S+$/i.test(doi)) {
      throw new InvalidLibraryReferenceError("Enter a valid DOI");
    }
    return {
      reference: { doi },
      itemType: "paper",
      canonicalUrl: `https://doi.org/${doi}`,
    };
  }
  if (input.arxiv_id) {
    const arxivId = normalizeArxivId(input.arxiv_id);
    if (!/^(?:\d{4}\.\d{4,5}|[a-z][a-z.-]*\/\d{7})$/i.test(arxivId)) {
      throw new InvalidLibraryReferenceError("Enter a valid arXiv ID");
    }
    return {
      reference: { arxiv_id: arxivId },
      itemType: "paper",
      canonicalUrl: `https://arxiv.org/abs/${arxivId}`,
    };
  }

  const url = normalizeUrl(input.url ?? "");
  const doiHostMatch = url.hostname.toLowerCase() === "doi.org"
    || url.hostname.toLowerCase() === "dx.doi.org";
  if (doiHostMatch) {
    const doi = normalizeDoi(url.pathname.slice(1));
    if (!/^10\.\d{4,9}\/\S+$/i.test(doi)) {
      throw new InvalidLibraryReferenceError("Enter a valid DOI URL");
    }
    return { reference: { doi }, itemType: "paper", canonicalUrl: `https://doi.org/${doi}` };
  }
  if (url.hostname.toLowerCase() === "arxiv.org") {
    const match = url.pathname.match(/^\/(?:abs|pdf)\/(.+?)(?:\.pdf)?$/i);
    if (match) {
      const arxivId = normalizeArxivId(match[1]);
      if (!/^(?:\d{4}\.\d{4,5}|[a-z][a-z.-]*\/\d{7})$/i.test(arxivId)) {
        throw new InvalidLibraryReferenceError("Enter a valid arXiv URL");
      }
      return {
        reference: { arxiv_id: arxivId },
        itemType: "paper",
        canonicalUrl: `https://arxiv.org/abs/${arxivId}`,
      };
    }
  }
  return { reference: { canonical_url: url.toString() }, itemType: "link", canonicalUrl: url.toString() };
}

const ITEM_PROJECTION = `
  ri.item_id, ri.item_type, ri.title, ri.abstract, ri.doi, ri.arxiv_id,
  ri.canonical_url, ri.publication_date, ri.publisher, ri.journal_name,
  ri.citation_count,
  (ri.publisher = 'Chanakya Synthetic Fixture (not a real publication)') AS is_synthetic,
  COALESCE((
    SELECT json_agg(json_build_object(
      'author_id', a.author_id,
      'full_name', a.full_name,
      'author_order', ia.author_order
    ) ORDER BY ia.author_order)
    FROM item_authors ia JOIN authors a ON a.author_id = ia.author_id
    WHERE ia.item_id = ri.item_id
  ), '[]'::json) AS authors,
  (SELECT count(*)::int FROM saved_items si WHERE si.item_id = ri.item_id) AS save_count,
  EXISTS (
    SELECT 1 FROM saved_items mine WHERE mine.item_id = ri.item_id AND mine.user_id = $1
  ) AS is_saved
`;

async function authenticatedMember(
  app: FastifyInstance,
  db: AccountDatabase,
  request: FastifyRequest,
  reply: FastifyReply,
): Promise<DatabaseRow | null> {
  return authenticatedUser(app, db, request, reply);
}

function respondWithReferenceError(reply: FastifyReply, error: unknown) {
  if (error instanceof InvalidLibraryReferenceError) {
    return reply.code(error.statusCode).send({ error: error.message });
  }
  throw error;
}

async function assertCollectionOwned(
  db: Queryable,
  collectionId: string | null | undefined,
  userId: string,
): Promise<void> {
  if (!collectionId) return;
  const result = await db.query(
    "SELECT collection_id FROM collections WHERE collection_id = $1 AND user_id = $2",
    [collectionId, userId],
  );
  if (!result.rows[0]) {
    throw new InvalidLibraryReferenceError("Collection not found", 404);
  }
}

export function registerLibraryRoutes(app: FastifyInstance, db: AccountDatabase): void {
  app.get("/library/items", async (request, reply) => {
    const parsed = ListSchema.safeParse(request.query);
    if (!parsed.success) return reply.code(400).send({ error: "Invalid library search" });
    const viewerId = optionalUserId(app, request);
    const { q, limit, offset } = parsed.data;
    const result = await db.query(
      `SELECT ${ITEM_PROJECTION}
       FROM research_items ri
       WHERE ri.merged_into_item_id IS NULL
         AND (
           $2::text = ''
           OR ri.search_vector @@ plainto_tsquery('english', $2)
           OR ri.doi ILIKE '%' || $2 || '%'
           OR ri.arxiv_id ILIKE '%' || $2 || '%'
           OR EXISTS (
             SELECT 1 FROM item_authors ia JOIN authors a ON a.author_id = ia.author_id
             WHERE ia.item_id = ri.item_id AND a.full_name ILIKE '%' || $2 || '%'
           )
         )
       ORDER BY ri.publication_date DESC NULLS LAST, ri.citation_count DESC, ri.title
       LIMIT $3 OFFSET $4`,
      [viewerId, q, limit, offset],
    );
    return { items: result.rows };
  });

  app.get("/library/items/:item_id", async (request, reply) => {
    const parsed = ItemParamsSchema.safeParse(request.params);
    if (!parsed.success) return reply.code(400).send({ error: "Invalid research item ID" });
    const viewerId = optionalUserId(app, request);
    const result = await db.query(
      `SELECT ${ITEM_PROJECTION}
       FROM research_items ri
       WHERE ri.item_id = $2 AND ri.merged_into_item_id IS NULL`,
      [viewerId, parsed.data.item_id],
    );
    if (!result.rows[0]) return reply.code(404).send({ error: "Research item not found" });
    await db.query(
      `INSERT INTO activity_events (user_id, event_type, target_item_id, metadata, occurred_at)
       VALUES ($1, 'view', $2, '{"panel":"library"}'::jsonb, now())`,
      [viewerId, parsed.data.item_id],
    ).catch(() => undefined);
    return { item: result.rows[0] };
  });

  app.get("/library/saves", async (request, reply) => {
    const user = await authenticatedMember(app, db, request, reply);
    if (!user) return reply;
    const parsed = SavedListSchema.safeParse(request.query);
    if (!parsed.success) return reply.code(400).send({ error: "Invalid saved research query" });
    const { q, limit, offset, collection_id: collectionId } = parsed.data;
    const result = await db.query(
      `SELECT si.saved_item_id, si.private_note, si.saved_at, si.collection_id,
              c.name AS collection_name, ${ITEM_PROJECTION}
       FROM saved_items si
       JOIN research_items ri ON ri.item_id = si.item_id
       LEFT JOIN collections c ON c.collection_id = si.collection_id
       WHERE si.user_id = $1 AND ri.merged_into_item_id IS NULL
         AND ($2::uuid IS NULL OR si.collection_id = $2)
         AND (
           $3::text = '' OR ri.search_vector @@ plainto_tsquery('english', $3)
           OR EXISTS (
             SELECT 1 FROM item_authors ia JOIN authors a ON a.author_id = ia.author_id
             WHERE ia.item_id = ri.item_id AND a.full_name ILIKE '%' || $3 || '%'
           )
         )
       ORDER BY si.saved_at DESC
       LIMIT $4 OFFSET $5`,
      [user.user_id, collectionId ?? null, q, limit, offset],
    );
    return { items: result.rows };
  });

  app.post("/library/saves", async (request, reply) => {
    const user = await authenticatedMember(app, db, request, reply);
    if (!user) return reply;
    const parsed = IdentifierSchema.safeParse(request.body);
    if (!parsed.success) {
      return reply.code(400).send({ error: "Invalid research item", details: parsed.error.issues });
    }
    const input = parsed.data;
    let lookup: ReturnType<typeof referenceFromInput>;
    try {
      lookup = referenceFromInput(input);
    } catch (error) {
      return respondWithReferenceError(reply, error);
    }
    try {
      const result = await transaction(db, async (client) => {
        await assertCollectionOwned(client, input.collection_id, String(user.user_id));
        const { reference, itemType, canonicalUrl } = lookup;
        let item = (await client.query(
          `SELECT item_id FROM research_items
           WHERE merged_into_item_id IS NULL AND ${
             "item_id" in reference ? "item_id = $1"
               : "doi" in reference ? "doi = $1"
                 : "arxiv_id" in reference ? "arxiv_id = $1"
                   : "canonical_url = $1"
           }
           LIMIT 1`,
          [Object.values(reference)[0]],
        )).rows[0];

        if (!item) {
          if ("item_id" in reference) {
            throw new InvalidLibraryReferenceError("Research item not found", 404);
          }
          if (!input.title) {
            throw new InvalidLibraryReferenceError(
              "This identifier is not in the library. Provide a title to add it.",
              404,
            );
          }
          const created = await client.query(
            `INSERT INTO research_items (item_type, title, doi, arxiv_id, canonical_url)
             VALUES ($1, $2, $3, $4, $5)
             ON CONFLICT DO NOTHING
             RETURNING item_id`,
            [
              itemType,
              input.title,
              "doi" in reference ? reference.doi : null,
              "arxiv_id" in reference ? reference.arxiv_id : null,
              canonicalUrl,
            ],
          );
          item = created.rows[0];
          if (!item) {
            item = (await client.query(
              `SELECT item_id FROM research_items
               WHERE merged_into_item_id IS NULL AND ${
                 "doi" in reference ? "doi = $1"
                   : "arxiv_id" in reference ? "arxiv_id = $1"
                     : "canonical_url = $1"
               }
               LIMIT 1`,
              [Object.values(reference)[0]],
            )).rows[0];
          }
        }
        if (!item || typeof item.item_id !== "string") {
          throw new Error("The research item could not be resolved");
        }

        const insertedSave = await client.query(
          `INSERT INTO saved_items (user_id, item_id, collection_id, private_note)
           VALUES ($1, $2, $3, $4)
           ON CONFLICT (user_id, item_id) DO NOTHING
           RETURNING saved_item_id`,
          [user.user_id, item.item_id, input.collection_id ?? null, input.private_note ?? null],
        );
        if (insertedSave.rows[0]) {
          await client.query(
            `INSERT INTO activity_events (user_id, event_type, target_item_id, metadata, occurred_at)
             VALUES ($1, 'save', $2, '{}'::jsonb, now())`,
            [user.user_id, item.item_id],
          );
        } else {
          await client.query(
            `UPDATE saved_items
             SET collection_id = COALESCE($3, collection_id),
                 private_note = CASE WHEN $4::boolean THEN $5 ELSE private_note END
             WHERE user_id = $1 AND item_id = $2`,
            [
              user.user_id,
              item.item_id,
              input.collection_id ?? null,
              input.private_note !== undefined,
              input.private_note ?? null,
            ],
          );
        }
        return { item_id: item.item_id };
      });

      const saved = await db.query(
        `SELECT si.saved_item_id, si.private_note, si.saved_at, si.collection_id,
                c.name AS collection_name, ${ITEM_PROJECTION}
         FROM saved_items si
         JOIN research_items ri ON ri.item_id = si.item_id
         LEFT JOIN collections c ON c.collection_id = si.collection_id
         WHERE si.user_id = $1 AND ri.item_id = $2`,
        [user.user_id, result.item_id],
      );
      if (!saved.rows[0]) throw new Error("The research item was not available after saving");
      return reply.code(201).send({ item: saved.rows[0] });
    } catch (error) {
      return respondWithReferenceError(reply, error);
    }
  });

  app.patch("/library/saves/:item_id", async (request, reply) => {
    const user = await authenticatedMember(app, db, request, reply);
    if (!user) return reply;
    const parsedParams = ItemParamsSchema.safeParse(request.params);
    const parsedBody = SaveUpdateSchema.safeParse(request.body);
    if (!parsedParams.success || !parsedBody.success) {
      return reply.code(400).send({ error: "Invalid saved-item update" });
    }
    try {
      await assertCollectionOwned(db, parsedBody.data.collection_id, String(user.user_id));
      const result = await db.query(
        `UPDATE saved_items
         SET collection_id = CASE WHEN $3::boolean THEN $4 ELSE collection_id END,
             private_note = CASE WHEN $5::boolean THEN $6 ELSE private_note END
         WHERE user_id = $1 AND item_id = $2
         RETURNING saved_item_id`,
        [
          user.user_id,
          parsedParams.data.item_id,
          parsedBody.data.collection_id !== undefined,
          parsedBody.data.collection_id ?? null,
          parsedBody.data.private_note !== undefined,
          parsedBody.data.private_note ?? null,
        ],
      );
      if (!result.rows[0]) return reply.code(404).send({ error: "Saved research not found" });
      return reply.code(204).send();
    } catch (error) {
      return respondWithReferenceError(reply, error);
    }
  });

  app.delete("/library/saves/:item_id", async (request, reply) => {
    const user = await authenticatedMember(app, db, request, reply);
    if (!user) return reply;
    const parsed = ItemParamsSchema.safeParse(request.params);
    if (!parsed.success) return reply.code(400).send({ error: "Invalid research item ID" });
    await transaction(db, async (client) => {
      const removed = await client.query(
        "DELETE FROM saved_items WHERE user_id = $1 AND item_id = $2 RETURNING item_id",
        [user.user_id, parsed.data.item_id],
      );
      if (removed.rows[0]) {
        await client.query(
          `INSERT INTO activity_events (user_id, event_type, target_item_id, metadata, occurred_at)
           VALUES ($1, 'unsave', $2, '{}'::jsonb, now())`,
          [user.user_id, parsed.data.item_id],
        );
      }
    });
    return reply.code(204).send();
  });

  app.get("/library/items/:item_id/also-saved", async (request, reply) => {
    const parsedParams = ItemParamsSchema.safeParse(request.params);
    const parsedQuery = z.object({ limit: z.coerce.number().int().min(1).max(20).default(5) })
      .strict().safeParse(request.query);
    if (!parsedParams.success || !parsedQuery.success) {
      return reply.code(400).send({ error: "Invalid recommendation request" });
    }
    const viewerId = optionalUserId(app, request);
    const result = await db.query(
      `SELECT ri.item_id, ri.title, ri.canonical_url, ri.doi, ri.arxiv_id,
              count(DISTINCT anchor.user_id)::int AS shared_savers,
              count(DISTINCT all_saves.user_id)::int AS save_count
       FROM saved_items anchor
       JOIN saved_items co_saved ON co_saved.user_id = anchor.user_id
         AND co_saved.item_id <> anchor.item_id
       JOIN research_items ri ON ri.item_id = co_saved.item_id
       LEFT JOIN saved_items all_saves ON all_saves.item_id = ri.item_id
       WHERE anchor.item_id = $1 AND ($2::uuid IS NULL OR anchor.user_id <> $2)
         AND ri.merged_into_item_id IS NULL
         AND (
           $2::uuid IS NULL
           OR NOT EXISTS (
             SELECT 1 FROM saved_items mine WHERE mine.user_id = $2 AND mine.item_id = ri.item_id
           )
         )
       GROUP BY ri.item_id
       ORDER BY shared_savers DESC, save_count DESC, ri.title
       LIMIT $3`,
      [parsedParams.data.item_id, viewerId, parsedQuery.data.limit],
    );
    return { items: result.rows };
  });

  app.get("/library/collections", async (request, reply) => {
    const user = await authenticatedMember(app, db, request, reply);
    if (!user) return reply;
    const result = await db.query(
      `SELECT c.collection_id, c.name, c.description, c.is_private, c.created_at,
              count(si.saved_item_id)::int AS item_count
       FROM collections c LEFT JOIN saved_items si ON si.collection_id = c.collection_id
       WHERE c.user_id = $1
       GROUP BY c.collection_id
       ORDER BY c.created_at DESC, c.name`,
      [user.user_id],
    );
    return { collections: result.rows };
  });

  app.post("/library/collections", async (request, reply) => {
    const user = await authenticatedMember(app, db, request, reply);
    if (!user) return reply;
    const parsed = CollectionSchema.safeParse(request.body);
    if (!parsed.success) return reply.code(400).send({ error: "Invalid collection" });
    const result = await db.query(
      `INSERT INTO collections (user_id, name, description, is_private)
       VALUES ($1, $2, $3, $4)
       RETURNING collection_id, name, description, is_private, created_at`,
      [user.user_id, parsed.data.name, parsed.data.description ?? null, parsed.data.is_private],
    );
    return reply.code(201).send({ collection: { ...result.rows[0], item_count: 0 } });
  });

  app.get("/library/collections/:collection_id", async (request, reply) => {
    const user = await authenticatedMember(app, db, request, reply);
    if (!user) return reply;
    const parsedParams = CollectionParamsSchema.safeParse(request.params);
    const parsedQuery = ListSchema.safeParse(request.query);
    if (!parsedParams.success || !parsedQuery.success) {
      return reply.code(400).send({ error: "Invalid collection request" });
    }
    const collection = await db.query(
      `SELECT collection_id, name, description, is_private, created_at
       FROM collections WHERE collection_id = $1 AND user_id = $2`,
      [parsedParams.data.collection_id, user.user_id],
    );
    if (!collection.rows[0]) return reply.code(404).send({ error: "Collection not found" });
    const items = await db.query(
      `SELECT si.saved_item_id, si.private_note, si.saved_at, si.collection_id,
              c.name AS collection_name, ${ITEM_PROJECTION}
       FROM saved_items si JOIN research_items ri ON ri.item_id = si.item_id
       LEFT JOIN collections c ON c.collection_id = si.collection_id
       WHERE si.user_id = $1 AND si.collection_id = $2
         AND (
           $3::text = '' OR ri.search_vector @@ plainto_tsquery('english', $3)
           OR EXISTS (
             SELECT 1 FROM item_authors ia JOIN authors a ON a.author_id = ia.author_id
             WHERE ia.item_id = ri.item_id AND a.full_name ILIKE '%' || $3 || '%'
           )
         )
       ORDER BY si.saved_at DESC LIMIT $4 OFFSET $5`,
      [
        user.user_id,
        parsedParams.data.collection_id,
        parsedQuery.data.q,
        parsedQuery.data.limit,
        parsedQuery.data.offset,
      ],
    );
    return { collection: collection.rows[0], items: items.rows };
  });

  app.patch("/library/collections/:collection_id", async (request, reply) => {
    const user = await authenticatedMember(app, db, request, reply);
    if (!user) return reply;
    const parsedParams = CollectionParamsSchema.safeParse(request.params);
    const parsedBody = CollectionUpdateSchema.safeParse(request.body);
    if (!parsedParams.success || !parsedBody.success) {
      return reply.code(400).send({ error: "Invalid collection update" });
    }
    const { name, description, is_private: isPrivate } = parsedBody.data;
    const result = await db.query(
      `UPDATE collections
       SET name = COALESCE($3, name),
           description = CASE WHEN $4::boolean THEN $5 ELSE description END,
           is_private = COALESCE($6, is_private)
       WHERE collection_id = $1 AND user_id = $2
       RETURNING collection_id, name, description, is_private, created_at`,
      [
        parsedParams.data.collection_id,
        user.user_id,
        name ?? null,
        description !== undefined,
        description ?? null,
        isPrivate ?? null,
      ],
    );
    if (!result.rows[0]) return reply.code(404).send({ error: "Collection not found" });
    return { collection: result.rows[0] };
  });

  app.delete("/library/collections/:collection_id", async (request, reply) => {
    const user = await authenticatedMember(app, db, request, reply);
    if (!user) return reply;
    const parsed = CollectionParamsSchema.safeParse(request.params);
    if (!parsed.success) return reply.code(400).send({ error: "Invalid collection ID" });
    const deleted = await transaction(db, async (client) => {
      const owned = await client.query(
        "SELECT collection_id FROM collections WHERE collection_id = $1 AND user_id = $2 FOR UPDATE",
        [parsed.data.collection_id, user.user_id],
      );
      if (!owned.rows[0]) return false;
      await client.query(
        "UPDATE saved_items SET collection_id = NULL WHERE collection_id = $1 AND user_id = $2",
        [parsed.data.collection_id, user.user_id],
      );
      await client.query(
        "DELETE FROM collections WHERE collection_id = $1 AND user_id = $2",
        [parsed.data.collection_id, user.user_id],
      );
      return true;
    });
    if (!deleted) return reply.code(404).send({ error: "Collection not found" });
    return reply.code(204).send();
  });
}
