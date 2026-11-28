import type { FastifyInstance, FastifyReply, FastifyRequest } from "fastify";
import { z } from "zod";
import {
  authenticatedUser,
  type AccountDatabase,
  type DatabaseRow,
} from "./accounts.js";

type AccountDbClient = Awaited<ReturnType<AccountDatabase["connect"]>>;
type Queryable = Pick<AccountDatabase, "query">;

const LinkSchema = z.object({
  url: z.string().trim().url().max(2048).refine((value) => /^https?:\/\//i.test(value), {
    message: "Only HTTP and HTTPS links are supported",
  }),
  label: z.string().trim().max(200).nullable().optional(),
}).strict();

const CreatePostSchema = z.object({
  content: z.string().trim().min(1).max(5000),
  visibility: z.enum(["public", "university", "followers"]).default("university"),
  topic_ids: z.array(z.string().uuid()).max(10).default([]),
  item_ids: z.array(z.string().uuid()).max(10).default([]),
  links: z.array(LinkSchema).max(5).default([]),
}).strict().refine((value) => new Set(value.topic_ids).size === value.topic_ids.length, {
  message: "Topic IDs must be unique",
}).refine((value) => new Set(value.item_ids).size === value.item_ids.length, {
  message: "Paper IDs must be unique",
}).refine((value) => new Set(value.links.map((link) => link.url)).size === value.links.length, {
  message: "Links must be unique",
});

const CreateCommentSchema = z.object({
  content: z.string().trim().min(1).max(3000),
  parent_comment_id: z.string().uuid().nullable().optional(),
}).strict();

const ListPostsSchema = z.object({
  feed: z.enum(["true", "false"]).default("true").transform((value) => value === "true"),
  topic_id: z.string().uuid().optional(),
  item_id: z.string().uuid().optional(),
  q: z.string().trim().max(200).default(""),
  limit: z.coerce.number().int().min(1).max(50).default(20),
  offset: z.coerce.number().int().min(0).max(1000).default(0),
}).strict();

const PostParamsSchema = z.object({ post_id: z.string().uuid() }).strict();
const CommentParamsSchema = z.object({
  post_id: z.string().uuid(),
  comment_id: z.string().uuid(),
}).strict();

const POST_SELECT = `
  SELECT p.post_id, p.content, p.visibility, p.created_at,
         json_build_object(
           'user_id', u.user_id,
           'full_name', u.full_name,
           'role', u.role,
           'department_name', d.name
         ) AS author,
         COALESCE((
           SELECT json_agg(json_build_object('topic_id', t.topic_id, 'name', t.name) ORDER BY t.name)
           FROM post_topics pt JOIN topics t ON t.topic_id = pt.topic_id
           WHERE pt.post_id = p.post_id
         ), '[]'::json) AS topics,
         COALESCE((
           SELECT json_agg(json_build_object(
             'item_id', ri.item_id,
             'title', ri.title,
             'canonical_url', ri.canonical_url,
             'doi', ri.doi,
             'arxiv_id', ri.arxiv_id
           ) ORDER BY pi.attached_at)
           FROM post_items pi JOIN research_items ri ON ri.item_id = pi.item_id
           WHERE pi.post_id = p.post_id
         ), '[]'::json) AS papers,
         COALESCE((
           SELECT json_agg(json_build_object(
             'post_link_id', pl.post_link_id,
             'url', pl.url,
             'label', pl.label
           ) ORDER BY pl.created_at)
           FROM post_links pl WHERE pl.post_id = p.post_id
         ), '[]'::json) AS links,
         (SELECT count(*)::int FROM post_votes pv WHERE pv.post_id = p.post_id) AS upvote_count,
         (SELECT count(*)::int FROM comments c WHERE c.post_id = p.post_id AND c.is_deleted = false) AS comment_count,
         EXISTS (
           SELECT 1 FROM post_votes pv WHERE pv.post_id = p.post_id AND pv.user_id = $1
         ) AS is_upvoted
  FROM posts p
  JOIN users u ON u.user_id = p.author_id
  LEFT JOIN departments d ON d.department_id = u.department_id
`;

class InvalidDiscussionReferenceError extends Error {
  constructor(message: string, readonly statusCode: 400 | 404 = 400) {
    super(message);
  }
}

async function transaction<T>(
  db: AccountDatabase,
  operation: (client: AccountDbClient) => Promise<T>,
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

async function getVisiblePost(
  db: Queryable,
  viewerId: string,
  postId: string,
): Promise<DatabaseRow | null> {
  const result = await db.query(
    `${POST_SELECT}
     WHERE p.post_id = $2 AND p.is_deleted = false
       AND (
         p.visibility <> 'followers'
         OR p.author_id = $1
         OR EXISTS (
           SELECT 1 FROM user_follows f WHERE f.follower_id = $1 AND f.followed_id = p.author_id
         )
       )`,
    [viewerId, postId],
  );
  return result.rows[0] ?? null;
}

function respondWithReferenceError(reply: FastifyReply, error: unknown) {
  if (error instanceof InvalidDiscussionReferenceError) {
    return reply.code(error.statusCode).send({ error: error.message });
  }
  throw error;
}

async function authenticatedMember(
  app: FastifyInstance,
  db: AccountDatabase,
  request: FastifyRequest,
  reply: FastifyReply,
): Promise<DatabaseRow | null> {
  return authenticatedUser(app, db, request, reply);
}

export function registerDiscussionRoutes(app: FastifyInstance, db: AccountDatabase): void {
  app.get("/posts", async (request, reply) => {
    const viewer = await authenticatedMember(app, db, request, reply);
    if (!viewer) return reply;
    const parsed = ListPostsSchema.safeParse(request.query);
    if (!parsed.success) {
      return reply.code(400).send({ error: "Invalid discussion search", details: parsed.error.issues });
    }

    const { feed, topic_id: topicId, item_id: itemId, q, limit, offset } = parsed.data;
    const result = await db.query(
      `${POST_SELECT}
       WHERE p.is_deleted = false
         AND (
           p.visibility <> 'followers'
           OR p.author_id = $1
           OR EXISTS (
             SELECT 1 FROM user_follows f WHERE f.follower_id = $1 AND f.followed_id = p.author_id
           )
         )
         AND (
           $2::boolean = false
           OR p.author_id = $1
           OR EXISTS (
             SELECT 1 FROM user_follows f WHERE f.follower_id = $1 AND f.followed_id = p.author_id
           )
           OR EXISTS (
             SELECT 1 FROM post_topics pt
             JOIN topic_follows tf ON tf.topic_id = pt.topic_id
             WHERE pt.post_id = p.post_id AND tf.user_id = $1
           )
           OR EXISTS (
             SELECT 1 FROM post_topics pt
             JOIN user_interests ui ON ui.topic_id = pt.topic_id
             WHERE pt.post_id = p.post_id AND ui.user_id = $1
           )
         )
         AND (
           $3::uuid IS NULL
           OR EXISTS (SELECT 1 FROM post_topics pt WHERE pt.post_id = p.post_id AND pt.topic_id = $3)
         )
         AND (
           $7::uuid IS NULL
           OR EXISTS (SELECT 1 FROM post_items pi WHERE pi.post_id = p.post_id AND pi.item_id = $7)
         )
         AND ($4::text = '' OR p.search_vector @@ plainto_tsquery('english', $4))
       ORDER BY p.created_at DESC, p.post_id
       LIMIT $5 OFFSET $6`,
      [viewer.user_id, feed, topicId ?? null, q, limit, offset, itemId ?? null],
    );
    return { posts: result.rows };
  });

  app.get("/posts/:post_id", async (request, reply) => {
    const viewer = await authenticatedMember(app, db, request, reply);
    if (!viewer) return reply;
    const parsed = PostParamsSchema.safeParse(request.params);
    if (!parsed.success) return reply.code(400).send({ error: "Invalid post ID" });
    const post = await getVisiblePost(db, String(viewer.user_id), parsed.data.post_id);
    if (!post) return reply.code(404).send({ error: "Discussion not found" });
    const comments = await db.query(
      `SELECT c.comment_id, c.post_id, c.parent_comment_id, c.content, c.created_at,
              json_build_object(
                'user_id', u.user_id,
                'full_name', u.full_name,
                'role', u.role,
                'department_name', d.name
              ) AS author
       FROM comments c
       JOIN users u ON u.user_id = c.author_id
       LEFT JOIN departments d ON d.department_id = u.department_id
       WHERE c.post_id = $1 AND c.is_deleted = false
       ORDER BY c.created_at, c.comment_id
       LIMIT 500`,
      [parsed.data.post_id],
    );
    return { post, comments: comments.rows };
  });

  app.post("/posts", async (request, reply) => {
    const author = await authenticatedMember(app, db, request, reply);
    if (!author) return reply;
    const parsed = CreatePostSchema.safeParse(request.body);
    if (!parsed.success) {
      return reply.code(400).send({ error: "Invalid discussion post", details: parsed.error.issues });
    }

    const input = parsed.data;
    try {
      const postId = await transaction(db, async (client) => {
        if (input.topic_ids.length > 0) {
          const topics = await client.query(
            "SELECT topic_id FROM topics WHERE topic_id = ANY($1::uuid[])",
            [input.topic_ids],
          );
          if (topics.rows.length !== input.topic_ids.length) {
            throw new InvalidDiscussionReferenceError("One or more selected topics do not exist");
          }
        }
        if (input.item_ids.length > 0) {
          const items = await client.query(
            `SELECT item_id FROM research_items
             WHERE item_id = ANY($1::uuid[]) AND merged_into_item_id IS NULL`,
            [input.item_ids],
          );
          if (items.rows.length !== input.item_ids.length) {
            throw new InvalidDiscussionReferenceError("One or more selected papers do not exist or are merged");
          }
        }
        const inserted = await client.query(
          `INSERT INTO posts (author_id, content, visibility)
           VALUES ($1, $2, $3) RETURNING post_id`,
          [author.user_id, input.content, input.visibility],
        );
        const createdPostId = inserted.rows[0]?.post_id;
        if (typeof createdPostId !== "string") {
          throw new Error("Post creation did not return a post ID");
        }
        if (input.topic_ids.length > 0) {
          await client.query(
            "INSERT INTO post_topics (post_id, topic_id) SELECT $1, unnest($2::uuid[])",
            [createdPostId, input.topic_ids],
          );
        }
        if (input.item_ids.length > 0) {
          await client.query(
            "INSERT INTO post_items (post_id, item_id) SELECT $1, unnest($2::uuid[])",
            [createdPostId, input.item_ids],
          );
        }
        if (input.links.length > 0) {
          await client.query(
            `INSERT INTO post_links (post_id, url, label)
             SELECT $1, link.url, link.label
             FROM jsonb_to_recordset($2::jsonb) AS link(url text, label varchar(200))`,
            [createdPostId, JSON.stringify(input.links)],
          );
        }
        await client.query(
          `INSERT INTO activity_events (user_id, event_type, target_post_id, metadata, occurred_at)
           VALUES ($1, 'post', $2, $3::jsonb, now())`,
          [
            author.user_id,
            createdPostId,
            JSON.stringify({
              visibility: input.visibility,
              topic_count: input.topic_ids.length,
              paper_count: input.item_ids.length,
              link_count: input.links.length,
            }),
          ],
        );
        return createdPostId;
      });

      const post = await getVisiblePost(db, String(author.user_id), postId);
      if (!post) throw new Error("Post was not available after creation");
      return reply.code(201).send({ post });
    } catch (error) {
      return respondWithReferenceError(reply, error);
    }
  });

  app.post("/posts/:post_id/comments", async (request, reply) => {
    const author = await authenticatedMember(app, db, request, reply);
    if (!author) return reply;
    const parsedParams = PostParamsSchema.safeParse(request.params);
    if (!parsedParams.success) return reply.code(400).send({ error: "Invalid post ID" });
    const parsedBody = CreateCommentSchema.safeParse(request.body);
    if (!parsedBody.success) {
      return reply.code(400).send({ error: "Invalid comment", details: parsedBody.error.issues });
    }

    try {
      const commentId = await transaction(db, async (client) => {
        const post = await getVisiblePost(client, String(author.user_id), parsedParams.data.post_id);
        if (!post) {
          throw new InvalidDiscussionReferenceError("Discussion not found", 404);
        }
        const parentId = parsedBody.data.parent_comment_id ?? null;
        if (parentId) {
          const parent = await client.query(
            `SELECT comment_id FROM comments
             WHERE comment_id = $1 AND post_id = $2 AND is_deleted = false`,
            [parentId, parsedParams.data.post_id],
          );
          if (!parent.rows[0]) {
            throw new InvalidDiscussionReferenceError("Reply target is not in this discussion");
          }
        }
        const inserted = await client.query(
          `INSERT INTO comments (post_id, author_id, parent_comment_id, content)
           VALUES ($1, $2, $3, $4) RETURNING comment_id`,
          [parsedParams.data.post_id, author.user_id, parentId, parsedBody.data.content],
        );
        const createdCommentId = inserted.rows[0]?.comment_id;
        if (typeof createdCommentId !== "string") {
          throw new Error("Comment creation did not return a comment ID");
        }
        await client.query(
          `INSERT INTO activity_events (user_id, event_type, target_post_id, metadata, occurred_at)
           VALUES ($1, 'comment', $2, $3::jsonb, now())`,
          [author.user_id, parsedParams.data.post_id, JSON.stringify({ parent_comment_id: parentId })],
        );
        return createdCommentId;
      });

      const result = await db.query(
        `SELECT c.comment_id, c.post_id, c.parent_comment_id, c.content, c.created_at,
                json_build_object(
                  'user_id', u.user_id,
                  'full_name', u.full_name,
                  'role', u.role,
                  'department_name', d.name
                ) AS author
         FROM comments c JOIN users u ON u.user_id = c.author_id
         LEFT JOIN departments d ON d.department_id = u.department_id
         WHERE c.comment_id = $1 AND c.is_deleted = false`,
        [commentId],
      );
      const comment = result.rows[0];
      if (!comment) throw new Error("Comment was not available after creation");
      return reply.code(201).send({ comment });
    } catch (error) {
      return respondWithReferenceError(reply, error);
    }
  });

  app.post("/posts/:post_id/upvote", async (request, reply) => {
    const voter = await authenticatedMember(app, db, request, reply);
    if (!voter) return reply;
    const parsed = PostParamsSchema.safeParse(request.params);
    if (!parsed.success) return reply.code(400).send({ error: "Invalid post ID" });
    const post = await getVisiblePost(db, String(voter.user_id), parsed.data.post_id);
    if (!post) return reply.code(404).send({ error: "Discussion not found" });
    await db.query(
      `WITH vote AS (
         INSERT INTO post_votes (user_id, post_id)
         VALUES ($1, $2) ON CONFLICT DO NOTHING
         RETURNING post_id
       )
       INSERT INTO activity_events (user_id, event_type, target_post_id, metadata, occurred_at)
       SELECT $1, 'upvote', vote.post_id, '{}'::jsonb, now() FROM vote`,
      [voter.user_id, parsed.data.post_id],
    );
    return reply.code(204).send();
  });

  app.delete("/posts/:post_id/upvote", async (request, reply) => {
    const voter = await authenticatedMember(app, db, request, reply);
    if (!voter) return reply;
    const parsed = PostParamsSchema.safeParse(request.params);
    if (!parsed.success) return reply.code(400).send({ error: "Invalid post ID" });
    const post = await getVisiblePost(db, String(voter.user_id), parsed.data.post_id);
    if (!post) return reply.code(404).send({ error: "Discussion not found" });
    await db.query("DELETE FROM post_votes WHERE user_id = $1 AND post_id = $2", [
      voter.user_id,
      parsed.data.post_id,
    ]);
    return reply.code(204).send();
  });

  app.delete("/posts/:post_id/comments/:comment_id", async (request, reply) => {
    const author = await authenticatedMember(app, db, request, reply);
    if (!author) return reply;
    const parsed = CommentParamsSchema.safeParse(request.params);
    if (!parsed.success) return reply.code(400).send({ error: "Invalid comment reference" });
    const result = await db.query(
      `UPDATE comments SET is_deleted = true
       WHERE comment_id = $1 AND post_id = $2 AND author_id = $3 AND is_deleted = false
       RETURNING comment_id`,
      [parsed.data.comment_id, parsed.data.post_id, author.user_id],
    );
    if (!result.rows[0]) return reply.code(404).send({ error: "Comment not found" });
    return reply.code(204).send();
  });
}
