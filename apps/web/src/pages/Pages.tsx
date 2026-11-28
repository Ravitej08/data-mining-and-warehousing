import { useEffect, useState, type ChangeEvent, type FormEvent } from "react";
import {
  Activity,
  ArrowUpRight,
  BookOpen,
  ChartNoAxesCombined,
  Database,
  FileText,
  Library,
  MessageSquareText,
  RotateCcw,
  Search,
  Send,
  ShieldAlert,
  Sparkles,
  TrendingUp,
  UsersRound,
} from "lucide-react";
import { Link, useParams } from "react-router-dom";
import "../analytics.css";
import {
  Badge,
  Breadcrumbs,
  Button,
  Card,
  EmptyState,
  ErrorState,
  Input,
  LoadingState,
  PageHeader,
  Tabs,
} from "../components/ui";
import {
  searchResearchItems,
  type ResearchSearchResponse,
  type SearchMode,
} from "../services/search";
import {
  fetchIngestionStatus,
  type IngestionRawRecordCounts,
  type IngestionRun,
  type IngestionSource,
  type IngestionStatusResponse,
} from "../services/ingestion";
import {
  fetchMonitoring,
  fetchTrends,
  type ActivitySeriesPoint,
  type DetectedActivityFlag,
  type MonitoringResponse,
  type StoredActivityFlag,
  type TrendPeriod,
  type TrendsResponse,
  type TrendingTopic,
} from "../services/trends";
import {
  askResearchAssistant,
  compareResearchPapers,
  summarizeResearchPaper,
  type AssistantAnswerResponse,
  type AssistantCitation,
  type PaperComparisonResponse,
  type PaperSummaryResponse,
} from "../services/assistant";
import {
  fetchProgrammes,
  fetchCurrentAccount,
  fetchDepartments,
  fetchFollowSummary,
  fetchPeople,
  fetchPerson,
  fetchTopics,
  loginAccount,
  logoutAccount,
  registerAccount,
  setPersonFollow,
  setTopicFollow,
  updateAccountProfile,
  type Programme,
  type AccountProfile,
  type Department,
  type Person,
  type ProfileUpdate,
  type Topic,
} from "../services/accounts";
import {
  createComment,
  createDiscussion,
  fetchDiscussion,
  fetchDiscussions,
  setPostUpvote,
  type DiscussionComment,
  type DiscussionPost,
} from "../services/discussions";
import {
  fetchAnalyticsOverview,
  refreshAnalytics,
  fetchAnalyticsDrilldown,
  type AnalyticsOverview,
  type AnalyticsFilters,
  type AnalyticsDrilldown,
} from "../services/analytics";
import { fetchRecommendations, type RecommendationsResponse } from "../services/recommendations";
import {
  createCollection,
  deleteCollection,
  fetchAlsoSaved,
  fetchCollection,
  fetchCollections,
  fetchLibraryItem,
  fetchLibraryItems,
  fetchSavedResearch,
  removeSavedResearch,
  saveResearch,
  updateSavedResearch,
  type LibraryItem,
  type ResearchCollection,
  type SavedResearch,
} from "../services/library";

const rootCrumb = { label: "Home", to: "/" };

function FoundationNote({ children = "This layout is ready for future feature integration. No live project data is loaded or changed here." }: { children?: string }) {
  return (
    <div className="foundation-note">
      <span className="foundation-note__icon"><Sparkles size={16} aria-hidden="true" /></span>
      <p><strong>Design foundation only</strong><span>{children}</span></p>
      <Badge>Not connected</Badge>
    </div>
  );
}

function PageIntro({
  section,
  title,
  description,
  path,
}: {
  section: string;
  title: string;
  description: string;
  path: string;
}) {
  return (
    <>
      <Breadcrumbs items={[rootCrumb, { label: section, to: path }, { label: title }]} />
      <PageHeader eyebrow={section} title={title} description={description} />
    </>
  );
}

function PageLayout({
  section,
  title,
  description,
  path,
  children,
}: {
  section: string;
  title: string;
  description: string;
  path: string;
  children: React.ReactNode;
}) {
  return (
    <div className="page-stack">
      <PageIntro section={section} title={title} description={description} path={path} />
      {children}
    </div>
  );
}

function FeatureCard({
  to,
  icon: Icon,
  title,
  description,
}: {
  to: string;
  icon: typeof BookOpen;
  title: string;
  description: string;
}) {
  return (
    <Link to={to} className="feature-card">
      <span className="feature-card__icon"><Icon size={19} strokeWidth={1.8} aria-hidden="true" /></span>
      <span className="feature-card__body"><strong>{title}</strong><span>{description}</span></span>
      <ArrowUpRight size={17} className="feature-card__arrow" aria-hidden="true" />
    </Link>
  );
}

export function HomePage() {
  const [account, setAccount] = useState<{ full_name?: string; role?: string; department_name?: string | null; programme_name?: string | null } | null>(null);

  useEffect(() => {
    let active = true;
    fetch("/api/me", { credentials: "include" })
      .then((res) => (res.ok ? res.json() : null))
      .then((data) => {
        if (active) setAccount(data);
      })
      .catch(() => {
        if (active) setAccount(null);
      });
    return () => {
      active = false;
    };
  }, []);

  const roleSummary: Record<string, { title: string; subtitle: string; ctaLabel: string; ctaTo: string }> = {
    student: {
      title: "Student Research Workspace",
      subtitle: "Explore course-aligned papers, save reading lists, and ask the research assistant.",
      ctaLabel: "Open Library",
      ctaTo: "/library",
    },
    faculty: {
      title: "Faculty & Mentorship Workspace",
      subtitle: "Guide departmental discussions, track emerging topics, and connect with researchers.",
      ctaLabel: "View Community",
      ctaTo: "/community",
    },
    researcher: {
      title: "Researcher Collaboration Workspace",
      subtitle: "Discover cross-department collaborators, recommendations, and citation trails.",
      ctaLabel: "Explore Recommendations",
      ctaTo: "/recommendations",
    },
    admin: {
      title: "Administrator Control Center",
      subtitle: "Monitor ingestion pipelines, abnormal activity signals, and university-wide analytics.",
      ctaLabel: "Open Analytics",
      ctaTo: "/admin/analytics",
    },
  };

  const activeRole = account?.role ? roleSummary[account.role] : null;

  return (
    <div className="page-stack">
      <Breadcrumbs items={[rootCrumb]} />
      <section className="welcome-panel">
        <div className="welcome-panel__copy">
          <p className="eyebrow">A place for shared inquiry</p>
          <h1>Research grows stronger <em>together.</em></h1>
          <p>Discover the spaces that will bring scholarship, conversation, and campus research into one considered commons.</p>
          <Link className="button button--primary" to="/search">Explore the commons <ArrowUpRight size={16} aria-hidden="true" /></Link>
        </div>
        <div className="welcome-panel__art" aria-hidden="true">
          <div className="welcome-panel__orbit welcome-panel__orbit--outer" />
          <div className="welcome-panel__orbit welcome-panel__orbit--inner" />
          <BookOpen className="welcome-panel__book" size={78} strokeWidth={1.1} />
          <span className="welcome-panel__dot welcome-panel__dot--one" />
          <span className="welcome-panel__dot welcome-panel__dot--two" />
          <span className="welcome-panel__dot welcome-panel__dot--three" />
        </div>
      </section>

      <FoundationNote />

      {activeRole && account && (
        <section className="section-block" aria-label="Role dashboard">
          <div className="section-heading">
            <div>
              <p className="eyebrow">Signed in as {account.role}{account.department_name ? ` ¬∑ ${account.department_name}` : ""}</p>
              <h2>{activeRole.title}</h2>
            </div>
            <Link className="button button--secondary" to={activeRole.ctaTo}>{activeRole.ctaLabel} <ArrowUpRight size={16} aria-hidden="true" /></Link>
          </div>
          <p>{activeRole.subtitle}{account.programme_name ? ` (${account.programme_name})` : ""}</p>
        </section>
      )}

      <section className="section-block">
        <div className="section-heading">
          <div><p className="eyebrow">Your research workspace</p><h2>Find your next starting point</h2></div>
          <span className="section-heading__aside">Explore a space</span>
        </div>
        <div className="feature-grid">
          <FeatureCard to="/search" icon={Search} title="Search research" description="Explore papers and scholarly topics." />
          <FeatureCard to="/community" icon={MessageSquareText} title="Join a discussion" description="Connect ideas through research conversations." />
          <FeatureCard to="/library" icon={Library} title="Build your library" description="Keep research and collections together." />
          <FeatureCard to="/people" icon={UsersRound} title="Meet researchers" description="Find people across the university community." />
        </div>
      </section>
    </div>
  );
}

const searchTabs = [
  { label: "Papers", value: "papers" },
  { label: "Library", value: "library" },
  { label: "People", value: "people" },
  { label: "Discussions", value: "discussions" },
];

function SaveToLibraryButton({
  itemId,
  onSaved,
  alreadySaved = false,
}: {
  itemId: string;
  onSaved?: () => void;
  alreadySaved?: boolean;
}) {
  const [isSaving, setIsSaving] = useState(false);
  const [saved, setSaved] = useState(alreadySaved);
  const [error, setError] = useState<string | null>(null);

  const save = async () => {
    if (isSaving || saved) return;
    setIsSaving(true);
    setError(null);
    try {
      await saveResearch({ item_id: itemId });
      setSaved(true);
      onSaved?.();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "The paper could not be saved.");
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <div className="library-save-action">
      <Button type="button" variant="secondary" disabled={isSaving || saved} onClick={() => void save()}>
        {isSaving ? "Saving‚Ä¶" : saved ? "Saved" : "Save to library"}
      </Button>
      {error === "Authentication required" ? (
        <span className="field__error" role="alert">Sign in on your <Link to="/profile">Profile</Link> to save this paper.</span>
      ) : error && <span className="field__error" role="alert">{error}</span>}
    </div>
  );
}

function PaperResult({ item }: { item: ResearchSearchResponse["results"][number] }) {
  return (
    <article className="paper-result">
      <div className="paper-result__content">
        <h2><Link to={`/library/items/${encodeURIComponent(item.item_id)}`}>{item.title}</Link></h2>
        <p className="paper-result__authors">
          {item.authors.length > 0
            ? item.authors.map((author) => author.name).join(", ")
            : "Author information unavailable"}
        </p>
        {item.abstract && <p className="paper-result__abstract">{item.abstract}</p>}
        <div className="paper-result__metadata">
          {item.year !== null && <Badge tone="navy">{item.year}</Badge>}
          {item.sources.map((source) => (
            <Badge key={`${source.source}-${source.external_id}`} tone="teal">{source.source}</Badge>
          ))}
          {item.is_synthetic && <Badge tone="amber">Synthetic fixture</Badge>}
          {item.doi && <span className="paper-result__identifier">DOI: {item.doi}</span>}
          {item.arxiv_id && <span className="paper-result__identifier">arXiv: {item.arxiv_id}</span>}
        </div>
      </div>
      <div className="paper-result__score" aria-label={`Relevance score ${item.score.toFixed(3)}`}>
        <span>Relevance</span>
        <strong>{item.score.toFixed(3)}</strong>
        <SaveToLibraryButton itemId={item.item_id} />
      </div>
    </article>
  );
}

export function SearchPage() {
  type SearchCategory = "papers" | "library" | "people" | "discussions";
  const [query, setQuery] = useState("");
  const [mode, setMode] = useState<SearchMode>("hybrid");
  const [category, setCategory] = useState<SearchCategory>("papers");
  const [response, setResponse] = useState<ResearchSearchResponse | null>(null);
  const [libraryResults, setLibraryResults] = useState<LibraryItem[]>([]);
  const [peopleResults, setPeopleResults] = useState<Person[]>([]);
  const [discussionResults, setDiscussionResults] = useState<DiscussionPost[]>([]);
  const [submittedQuery, setSubmittedQuery] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const clearResults = () => {
    setResponse(null);
    setLibraryResults([]);
    setPeopleResults([]);
    setDiscussionResults([]);
  };

  const runSearch = async () => {
    const trimmedQuery = query.trim();
    if (!trimmedQuery || isLoading) return;

    setIsLoading(true);
    setError(null);
    clearResults();
    setSubmittedQuery(trimmedQuery);
    try {
      if (category === "papers") {
        setResponse(await searchResearchItems({ query: trimmedQuery, mode }));
      } else if (category === "library") {
        setLibraryResults(await fetchLibraryItems(trimmedQuery));
      } else {
        const account = await fetchCurrentAccount();
        if (!account) throw new Error("Sign in on your Profile to search people and discussions.");
        if (category === "people") {
          setPeopleResults(await fetchPeople(trimmedQuery.slice(0, 150)));
        } else {
          setDiscussionResults(await fetchDiscussions({
            feed: false,
            query: trimmedQuery.slice(0, 200),
          }));
        }
      }
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Search is temporarily unavailable.");
    } finally {
      setIsLoading(false);
    }
  };

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    void runSearch();
  };

  const handleModeChange = (event: ChangeEvent<HTMLSelectElement>) => {
    const nextMode = event.currentTarget.value;
    if (nextMode === "keyword" || nextMode === "semantic" || nextMode === "hybrid") {
      setMode(nextMode);
    }
  };

  const handleCategoryChange = (value: string) => {
    if (value !== "papers" && value !== "library" && value !== "people" && value !== "discussions") return;
    setCategory(value);
    setError(null);
    setSubmittedQuery("");
    clearResults();
  };

  const categoryLabel = {
    papers: "scholarly papers",
    library: "the university library",
    people: "university members",
    discussions: "discussions",
  }[category];

  return (
    <PageLayout
      section="Discovery"
      title="Search the commons"
      description="A unified starting point for research, people, conversations, and topics."
      path="/search"
    >
      <Card className="search-workspace">
        <form className="search-workspace__form" onSubmit={handleSubmit}>
          <Input
            inputId="research-query"
            label="Research query"
            placeholder={`Search ${categoryLabel}`}
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            maxLength={500}
            required
          />
          {category === "papers" && <div className="field search-mode-field">
            <label className="field__label" htmlFor="search-mode">Search mode</label>
            <select
              id="search-mode"
              className="input"
              value={mode}
              onChange={handleModeChange}
              disabled={isLoading}
            >
              <option value="keyword">Keyword</option>
              <option value="semantic">Semantic</option>
              <option value="hybrid">Hybrid</option>
            </select>
          </div>}
          <Button type="submit" disabled={!query.trim() || isLoading}>
            <Search size={16} aria-hidden="true" /> {isLoading ? "Searching‚Ä¶" : "Search"}
          </Button>
        </form>
        <div className="search-workspace__meta">
          <span>{category === "papers" ? "Keyword, semantic, and hybrid paper ranking." : `Search ${categoryLabel} using the existing university catalogue and directory.`}</span>
        </div>
        <Tabs items={searchTabs} value={category} onChange={handleCategoryChange} label="Search result categories" />
        <div className="search-results" aria-live="polite">
          {isLoading ? (
            <LoadingState label={`Searching ${categoryLabel}Ö`} />
          ) : error ? (
            <ErrorState title="Search could not be completed" onRetry={() => void runSearch()}>
              {error}
            </ErrorState>
          ) : category === "papers" && response ? (
            response.results.length > 0 ? (
              <>
                <p className="search-results__summary">
                  {response.results.length} {response.results.length === 1 ? "paper" : "papers"} returned for ‚Äú{submittedQuery}‚Äù
                </p>
                <div className="paper-result-list">
                  {response.results.map((item) => <PaperResult key={item.item_id} item={item} />)}
                </div>
              </>
            ) : (
              <EmptyState title="No papers found">
                No research papers matched ‚Äú{submittedQuery}‚Äù. Try a different query or search mode.
              </EmptyState>
            )
          ) : category === "library" && submittedQuery ? (
            libraryResults.length ? <div className="library-item-list">{libraryResults.map((item) => (
              <article className="library-item" key={item.item_id}>
                <div className="library-item__main">
                  <h2><Link to={`/library/items/${encodeURIComponent(item.item_id)}`}>{item.title}</Link></h2>
                  <p>{item.authors.length ? item.authors.map((author) => author.full_name).join(", ") : "Author information unavailable"}</p>
                  {item.publication_date && <Badge tone="navy">{item.publication_date.slice(0, 4)}</Badge>}
                  {item.abstract && <p>{item.abstract}</p>}
                </div>
                <SaveToLibraryButton itemId={item.item_id} alreadySaved={item.is_saved} />
              </article>
            ))}</div> : <EmptyState title="No library items found">No catalogue records matched ì{submittedQuery}î.</EmptyState>
          ) : category === "people" && submittedQuery ? (
            peopleResults.length ? <div className="directory-list">{peopleResults.map((person) => (
              <article className="directory-person" key={person.user_id}>
                <div className="directory-person__identity">
                  <h2><Link to={`/people/${encodeURIComponent(person.user_id)}`}>{person.full_name}</Link></h2>
                  <p>{person.role}{person.department_name ? ` ∑ ${person.department_name}` : ""}</p>
                </div>
                {person.research_interests_text && <p className="directory-person__interests">{person.research_interests_text}</p>}
                {person.interests.length > 0 && <div className="directory-person__topics">{person.interests.map((interest) => <Badge key={interest.topic_id} tone="teal">{interest.name}</Badge>)}</div>}
              </article>
            ))}</div> : <EmptyState title="No members found">No university members matched ì{submittedQuery}î.</EmptyState>
          ) : category === "discussions" && submittedQuery ? (
            discussionResults.length ? <div className="discussion-feed">{discussionResults.map((post) => (
              <article className="discussion-post" key={post.post_id}>
                <header className="discussion-post__header"><div><strong>{post.author.full_name}</strong><span>{post.author.role}{post.author.department_name ? ` ∑ ${post.author.department_name}` : ""}</span></div><time dateTime={post.created_at}>{new Date(post.created_at).toLocaleString()}</time></header>
                <p className="discussion-post__content">{post.content}</p>
                {post.topics.length > 0 && <div className="discussion-post__topics">{post.topics.map((topic) => <Badge key={topic.topic_id} tone="teal">{topic.name}</Badge>)}</div>}
                <Link to={`/community/posts/${encodeURIComponent(post.post_id)}`} className="discussion-post__comments">Open discussion ∑ {post.comment_count} {post.comment_count === 1 ? "comment" : "comments"}</Link>
              </article>
            ))}</div> : <EmptyState title="No discussions found">No visible discussions matched ì{submittedQuery}î.</EmptyState>
          ) : (
            <EmptyState title={`Search ${categoryLabel}`}>
              Enter a query to find matching {categoryLabel}.
            </EmptyState>
          )}
        </div>
      </Card>
    </PageLayout>
  );
}

function DiscussionPostCard({
  post,
  votePending,
  onVote,
}: {
  post: DiscussionPost;
  votePending: boolean;
  onVote: (post: DiscussionPost) => void;
}) {
  return (
    <article className="discussion-post">
      <header className="discussion-post__header">
        <div>
          <strong>{post.author.full_name}</strong>
          <span>{post.author.role}{post.author.department_name ? ` ¬∑ ${post.author.department_name}` : ""}</span>
        </div>
        <time dateTime={post.created_at}>{new Date(post.created_at).toLocaleString()}</time>
      </header>
      <p className="discussion-post__content">{post.content}</p>
      {post.topics.length > 0 && (
        <div className="discussion-post__topics">
          {post.topics.map((topic) => <Badge key={topic.topic_id} tone="teal">{topic.name}</Badge>)}
        </div>
      )}
      {post.papers.length > 0 && (
        <div className="discussion-post__attachments" aria-label="Attached research papers">
          {post.papers.map((paper) => (
            <article className="discussion-paper" key={paper.item_id}>
              <h3><Link to={`/library/items/${paper.item_id}`}>{paper.title}</Link></h3>
              <div>
                {paper.doi && <span>DOI: {paper.doi}</span>}
                {paper.arxiv_id && <span>arXiv: {paper.arxiv_id}</span>}
                {paper.canonical_url && <a href={paper.canonical_url} target="_blank" rel="noreferrer">Original source</a>}
              </div>
            </article>
          ))}
        </div>
      )}
      {post.links.length > 0 && (
        <ul className="discussion-post__links" aria-label="Attached links">
          {post.links.map((link) => (
            <li key={link.post_link_id}>
              <ArrowUpRight size={14} aria-hidden="true" />
              <a href={link.url} target="_blank" rel="noreferrer">{link.label || link.url}</a>
            </li>
          ))}
        </ul>
      )}
      <footer className="discussion-post__actions">
        <Button
          type="button"
          variant={post.is_upvoted ? "secondary" : "ghost"}
          disabled={votePending}
          onClick={() => onVote(post)}
        >
          {post.is_upvoted ? "Upvoted" : "Upvote"} ¬∑ {post.upvote_count}
        </Button>
        <Link to={`/community/posts/${post.post_id}`} className="discussion-post__comments">
          {post.comment_count} {post.comment_count === 1 ? "comment" : "comments"}
        </Link>
        <Badge>{post.visibility}</Badge>
      </footer>
    </article>
  );
}

export function CommunityPage() {
  const [sectionTab, setSectionTab] = useState<"discussions" | "posts">("discussions");
  const [posts, setPosts] = useState<DiscussionPost[]>([]);
  const [topics, setTopics] = useState<Topic[]>([]);
  const [feed, setFeed] = useState("feed");
  const [topicId, setTopicId] = useState("");
  const [query, setQuery] = useState("");
  const [submittedQuery, setSubmittedQuery] = useState("");
  const [canCreate, setCanCreate] = useState(false);
  const [isLoading, setIsLoading] = useState(true);
  const [isCreating, setIsCreating] = useState(false);
  const [composerOpen, setComposerOpen] = useState(false);
  const [content, setContent] = useState("");
  const [visibility, setVisibility] = useState<DiscussionPost["visibility"]>("university");
  const [selectedTopics, setSelectedTopics] = useState<string[]>([]);
  const [composerTopicSearch, setComposerTopicSearch] = useState("");
  const [paperQuery, setPaperQuery] = useState("");
  const [paperResults, setPaperResults] = useState<ResearchSearchResponse["results"]>([]);
  const [selectedPapers, setSelectedPapers] = useState<ResearchSearchResponse["results"]>([]);
  const [linkUrl, setLinkUrl] = useState("");
  const [linkLabel, setLinkLabel] = useState("");
  const [links, setLinks] = useState<Array<{ url: string; label: string }>>([]);
  const [error, setError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [pendingVote, setPendingVote] = useState<string | null>(null);
  const composerTopics = topics
    .filter((topic) => topic.name.toLocaleLowerCase().includes(composerTopicSearch.trim().toLocaleLowerCase()))
    .slice(0, 30);

  useEffect(() => {
    let active = true;
    setIsLoading(true);
    setError(null);
    const catalogRequest = fetchTopics().then((nextTopics) => {
      if (active) setTopics(nextTopics);
    }).catch((requestError: unknown) => {
      if (active) setError(requestError instanceof Error ? requestError.message : "Discussion topics could not be loaded.");
    });
    const postRequest = fetchCurrentAccount().then((current) => {
      if (!current) throw new Error("Authentication required");
      if (active) setCanCreate(true);
      return fetchDiscussions({
        feed: feed === "feed",
        query: submittedQuery,
        topicId: topicId || undefined,
      });
    }).then((result) => {
      if (active) setPosts(result);
    }).catch((requestError: unknown) => {
      if (!active) return;
      setCanCreate(false);
      setError(requestError instanceof Error ? requestError.message : "Discussions could not be loaded.");
    });
    Promise.all([catalogRequest, postRequest]).finally(() => {
      if (active) setIsLoading(false);
    });
    return () => {
      active = false;
    };
  }, [feed, topicId, submittedQuery, attempt]);

  const toggleVote = async (post: DiscussionPost) => {
    if (pendingVote) return;
    const nextUpvoted = !post.is_upvoted;
    setPendingVote(post.post_id);
    setError(null);
    try {
      await setPostUpvote(post.post_id, nextUpvoted);
      setPosts((current) => current.map((entry) => entry.post_id === post.post_id
        ? {
          ...entry,
          is_upvoted: nextUpvoted,
          upvote_count: Math.max(0, entry.upvote_count + (nextUpvoted ? 1 : -1)),
        }
        : entry));
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "The upvote could not be saved.");
    } finally {
      setPendingVote(null);
    }
  };

  const searchAttachedPapers = async () => {
    const trimmed = paperQuery.trim();
    if (!trimmed) return;
    setError(null);
    try {
      const result = await searchResearchItems({ query: trimmed, mode: "hybrid", limit: 5 });
      setPaperResults(result.results);
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Paper search failed.");
    }
  };

  const addLink = () => {
    const trimmedUrl = linkUrl.trim();
    if (links.length >= 5) {
      setError("A post can include up to five links.");
      return;
    }
    if (!/^https?:\/\//i.test(trimmedUrl) || links.some((link) => link.url === trimmedUrl)) {
      setError("Enter a unique HTTP or HTTPS link.");
      return;
    }
    setLinks((current) => [...current, { url: trimmedUrl, label: linkLabel.trim() }]);
    setLinkUrl("");
    setLinkLabel("");
    setError(null);
  };

  const submitPost = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setIsCreating(true);
    setError(null);
    try {
      const post = await createDiscussion({
        content,
        visibility,
        topic_ids: selectedTopics,
        item_ids: selectedPapers.map((paper) => paper.item_id),
        links,
      });
      setPosts((current) => [post, ...current.filter((entry) => entry.post_id !== post.post_id)]);
      setContent("");
      setSelectedTopics([]);
      setSelectedPapers([]);
      setLinks([]);
      setComposerOpen(false);
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Your discussion could not be created.");
    } finally {
      setIsCreating(false);
    }
  };

  const toggleSelectedPaper = (item: ResearchSearchResponse["results"][number]) => {
    if (selectedPapers.some((paper) => paper.item_id === item.item_id)) {
      setSelectedPapers((current) => current.filter((paper) => paper.item_id !== item.item_id));
    } else if (selectedPapers.length >= 10) {
      setError("A post can include up to ten papers.");
    } else {
      setSelectedPapers((current) => [...current, item]);
    }
  };

  const toggleSelectedTopic = (id: string) => {
    setSelectedTopics((current) => current.includes(id)
      ? current.filter((topicIdValue) => topicIdValue !== id)
      : [...current, id]);
  };

  return (
    <PageLayout section="Community" title={sectionTab === "posts" ? "Posts" : "Discussions"} description={sectionTab === "posts" ? "Share research updates, resources, and ideas with your university community." : "Ask questions and have deeper research conversations with your university community."} path="/community">
      <Tabs
        items={[
          { label: "Discussions", value: "discussions" },
          { label: "Posts", value: "posts" },
        ]}
        value={sectionTab}
        onChange={(value) => setSectionTab(value as "discussions" | "posts")}
        label="Community sections"
      />
      <div className="discussion-toolbar">
        <Tabs
          items={[
            { label: "Your feed", value: "feed" },
            { label: sectionTab === "posts" ? "All posts" : "All discussions", value: "all" },
          ]}
          value={feed}
          onChange={setFeed}
          label={sectionTab === "posts" ? "Post feed" : "Discussion feed"}
        />
        <Button type="button" onClick={() => setComposerOpen((open) => !open)} disabled={!canCreate}>
          {composerOpen ? "Close composer" : sectionTab === "posts" ? "Create Post" : "Start a discussion"}
        </Button>
      </div>
      {composerOpen && (
        <Card className="discussion-composer-card">
          <h2>{sectionTab === "posts" ? "Create a post" : "Start a discussion"}</h2>
          <form className="discussion-composer" onSubmit={submitPost}>
            <label className="field" htmlFor="discussion-content">
              <span className="field__label">What would you like to discuss?</span>
              <textarea
                className="input discussion-composer__content"
                id="discussion-content"
                required
                maxLength={5000}
                value={content}
                onChange={(event) => setContent(event.target.value)}
              />
            </label>
            <label className="field" htmlFor="discussion-visibility">
              <span className="field__label">Who can see this?</span>
              <select className="input" id="discussion-visibility" value={visibility} onChange={(event) => {
                if (event.target.value === "public" || event.target.value === "university" || event.target.value === "followers") {
                  setVisibility(event.target.value);
                }
              }}>
                <option value="university">University</option>
                <option value="public">Public</option>
                <option value="followers">Followers only</option>
              </select>
            </label>
            <fieldset className="discussion-topic-picker">
              <legend>Tag research topics</legend>
              <Input inputId="discussion-topic-search" label="Find a topic" placeholder="Search topics" value={composerTopicSearch} onChange={(event) => setComposerTopicSearch(event.target.value)} />
              <p className="muted-copy">{selectedTopics.length} of 10 topics selected</p>
              {composerTopics.map((topic) => (
                <label key={topic.topic_id}>
                  <input
                    type="checkbox"
                    checked={selectedTopics.includes(topic.topic_id)}
                    disabled={selectedTopics.length >= 10 && !selectedTopics.includes(topic.topic_id)}
                    onChange={() => toggleSelectedTopic(topic.topic_id)}
                  />
                  <span>{topic.name}</span>
                </label>
              ))}
              {composerTopics.length === 0 && <span className="muted-copy">No topics match your search.</span>}
            </fieldset>
            <section className="discussion-attachment-picker" aria-label="Attach research papers">
              <h3>Attach research papers</h3>
              <div className="discussion-attachment-picker__search">
                <Input inputId="attached-paper-search" label="Find a paper" placeholder="Search title, abstract, or author" value={paperQuery} onChange={(event) => setPaperQuery(event.target.value)} />
                <Button type="button" variant="secondary" disabled={!paperQuery.trim()} onClick={() => void searchAttachedPapers()}>Search papers</Button>
              </div>
              {paperResults.length > 0 && (
                <div className="discussion-paper-results">
                  {paperResults.map((paper) => {
                    const selected = selectedPapers.some((entry) => entry.item_id === paper.item_id);
                    return (
                      <button className="discussion-paper-option" type="button" key={paper.item_id} onClick={() => toggleSelectedPaper(paper)}>
                        <span>{paper.title}</span><Badge tone={selected ? "teal" : "neutral"}>{selected ? "Selected" : "Attach"}</Badge>
                      </button>
                    );
                  })}
                </div>
              )}
              {selectedPapers.length > 0 && <p className="muted-copy">{selectedPapers.length} of 10 papers attached.</p>}
            </section>
            <section className="discussion-attachment-picker" aria-label="Attach links">
              <h3>Attach a link</h3>
              <div className="discussion-link-entry">
                <Input inputId="discussion-link-url" label="URL" type="url" maxLength={2048} placeholder="https://‚Ä¶" value={linkUrl} onChange={(event) => setLinkUrl(event.target.value)} />
                <Input inputId="discussion-link-label" label="Label (optional)" maxLength={200} value={linkLabel} onChange={(event) => setLinkLabel(event.target.value)} />
                <Button type="button" variant="secondary" onClick={addLink}>Add link</Button>
              </div>
              {links.length > 0 && (
                <ul className="discussion-selected-links">
                  {links.map((link) => (
                    <li key={link.url}>
                      <span>{link.label || link.url}</span>
                      <Button type="button" variant="ghost" onClick={() => setLinks((current) => current.filter((entry) => entry.url !== link.url))}>Remove</Button>
                    </li>
                  ))}
                </ul>
              )}
            </section>
            <Button type="submit" disabled={isCreating}>{isCreating ? "Publishing‚Ä¶" : "Publish discussion"}</Button>
          </form>
        </Card>
      )}
      <Card>
        <form className="discussion-filters" onSubmit={(event) => {
          event.preventDefault();
          setSubmittedQuery(query.trim());
        }}>
          <Input inputId="discussion-search" label="Search discussions" placeholder="Search post text" value={query} onChange={(event) => setQuery(event.target.value)} />
          <label className="field" htmlFor="discussion-topic-filter">
            <span className="field__label">Topic</span>
            <select className="input" id="discussion-topic-filter" value={topicId} onChange={(event) => setTopicId(event.target.value)}>
              <option value="">All topics</option>
              {topics.map((topic) => <option key={topic.topic_id} value={topic.topic_id}>{topic.name}</option>)}
            </select>
          </label>
          <Button type="submit" variant="secondary" disabled={isLoading}>Search</Button>
        </form>
        {error && (
          <ErrorState
            title={error === "Authentication required" ? "Sign in to join discussions" : "Discussion request failed"}
            onRetry={() => setAttempt((value) => value + 1)}
          >
            {error === "Authentication required"
              ? <>Sign in from your <Link to="/profile">profile page</Link> to create posts, comment, and upvote.</>
              : error}
          </ErrorState>
        )}
        {isLoading && <LoadingState label="Loading discussions" />}
        {!isLoading && !error && posts.length === 0 && (
          <EmptyState title="No discussions match these filters">Try another topic or search term, or switch to all discussions.</EmptyState>
        )}
        {!isLoading && !error && posts.length > 0 && (
          <div className="discussion-list">
            {posts.map((post) => (
              <DiscussionPostCard
                key={post.post_id}
                post={post}
                votePending={pendingVote === post.post_id}
                onVote={(selectedPost) => void toggleVote(selectedPost)}
              />
            ))}
          </div>
        )}
      </Card>
    </PageLayout>
  );
}

export function DiscussionDetailPage() {
  const { postId } = useParams();
  const [post, setPost] = useState<DiscussionPost | null>(null);
  const [comments, setComments] = useState<DiscussionComment[]>([]);
  const [commentText, setCommentText] = useState("");
  const [replyTarget, setReplyTarget] = useState<DiscussionComment | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [pendingVote, setPendingVote] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let active = true;
    setIsLoading(true);
    setError(null);
    if (!postId) {
      setError("A valid discussion ID is required.");
      setIsLoading(false);
      return () => {
        active = false;
      };
    }
    fetchDiscussion(postId).then((result) => {
      if (!active) return;
      setPost(result.post);
      setComments(result.comments);
    }).catch((requestError: unknown) => {
      if (active) setError(requestError instanceof Error ? requestError.message : "The discussion could not be loaded.");
    }).finally(() => {
      if (active) setIsLoading(false);
    });
    return () => {
      active = false;
    };
  }, [postId, attempt]);

  const submitComment = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!post) return;
    setIsSubmitting(true);
    setError(null);
    try {
      const comment = await createComment(post.post_id, {
        content: commentText,
        parent_comment_id: replyTarget?.comment_id ?? null,
      });
      setComments((current) => [...current, comment]);
      setPost((current) => current ? { ...current, comment_count: current.comment_count + 1 } : current);
      setCommentText("");
      setReplyTarget(null);
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Your comment could not be added.");
    } finally {
      setIsSubmitting(false);
    }
  };

  const toggleVote = async () => {
    if (!post || pendingVote) return;
    const nextUpvoted = !post.is_upvoted;
    setPendingVote(true);
    setError(null);
    try {
      await setPostUpvote(post.post_id, nextUpvoted);
      setPost((current) => current ? {
        ...current,
        is_upvoted: nextUpvoted,
        upvote_count: Math.max(0, current.upvote_count + (nextUpvoted ? 1 : -1)),
      } : current);
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "The upvote could not be saved.");
    } finally {
      setPendingVote(false);
    }
  };

  return (
    <PageLayout section="Community" title="Discussion thread" description="Continue the research conversation with comments and replies." path="/community">
      <Link to="/community" className="discussion-back-link">‚Üê Back to discussions</Link>
      {isLoading && <LoadingState label="Loading discussion thread" />}
      {error && (
        <ErrorState
          title={error === "Authentication required" ? "Sign in to join this discussion" : "Discussion unavailable"}
          onRetry={() => setAttempt((value) => value + 1)}
        >
          {error === "Authentication required"
            ? <>Sign in from your <Link to="/profile">profile page</Link> to comment and upvote.</>
            : error}
        </ErrorState>
      )}
      {post && !error && (
        <>
          <Card>
            <DiscussionPostCard post={post} votePending={pendingVote} onVote={() => void toggleVote()} />
          </Card>
          <Card className="discussion-thread">
            <h2>Comments and replies</h2>
            {comments.length === 0 && <EmptyState title="Start the conversation">Add the first comment or question on this post.</EmptyState>}
            {comments.length > 0 && (
              <div className="discussion-comments">
                {comments.map((comment) => (
                  <article className={`discussion-comment ${comment.parent_comment_id ? "discussion-comment--reply" : ""}`} key={comment.comment_id}>
                    <header><strong>{comment.author.full_name}</strong><time dateTime={comment.created_at}>{new Date(comment.created_at).toLocaleString()}</time></header>
                    {comment.parent_comment_id && <p className="discussion-comment__reply-note">Reply in this thread</p>}
                    <p>{comment.content}</p>
                    <Button type="button" variant="ghost" onClick={() => setReplyTarget(comment)}>Reply</Button>
                  </article>
                ))}
              </div>
            )}
            <form className="discussion-comment-form" onSubmit={submitComment}>
              {replyTarget && (
                <div className="discussion-replying">
                  Replying to {replyTarget.author.full_name}
                  <Button type="button" variant="ghost" onClick={() => setReplyTarget(null)}>Cancel reply</Button>
                </div>
              )}
              <label className="field" htmlFor="discussion-comment">
                <span className="field__label">Your comment</span>
                <textarea className="input discussion-composer__content" id="discussion-comment" required maxLength={3000} value={commentText} onChange={(event) => setCommentText(event.target.value)} />
              </label>
              <Button type="submit" disabled={isSubmitting}>{isSubmitting ? "Posting‚Ä¶" : replyTarget ? "Post reply" : "Post comment"}</Button>
            </form>
          </Card>
        </>
      )}
    </PageLayout>
  );
}

function LibraryItemCard({
  item,
  onSaved,
}: {
  item: LibraryItem;
  onSaved?: () => void;
}) {
  return (
    <article className="library-item">
      <div className="library-item__main">
        <h2><Link to={`/library/items/${encodeURIComponent(item.item_id)}`}>{item.title}</Link></h2>
        <p className="paper-result__authors">
          {item.authors.length > 0
            ? item.authors.map((author) => author.full_name).join(", ")
            : "Author information unavailable"}
        </p>
        {item.abstract && <p className="paper-result__abstract">{item.abstract}</p>}
        <div className="paper-result__metadata">
          {item.publication_date && <Badge tone="navy">{item.publication_date.slice(0, 4)}</Badge>}
          <Badge tone="teal">{item.save_count} {item.save_count === 1 ? "save" : "saves"}</Badge>
          {item.doi && <span className="paper-result__identifier">DOI: {item.doi}</span>}
          {item.arxiv_id && <span className="paper-result__identifier">arXiv: {item.arxiv_id}</span>}
          {item.publisher && <span className="paper-result__identifier">{item.publisher}</span>}
        </div>
        {item.canonical_url && (
          <a className="library-original-link" href={item.canonical_url} target="_blank" rel="noreferrer">
            Open original source
          </a>
        )}
      </div>
      <SaveToLibraryButton itemId={item.item_id} onSaved={onSaved} alreadySaved={item.is_saved} />
    </article>
  );
}

function SavedResearchCard({
  item,
  collections,
  onChanged,
}: {
  item: SavedResearch;
  collections: ResearchCollection[];
  onChanged: () => void;
}) {
  const [note, setNote] = useState(item.private_note ?? "");
  const [collectionId, setCollectionId] = useState(item.collection_id ?? "");
  const [isSaving, setIsSaving] = useState(false);
  const [isRemoving, setIsRemoving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const saveChanges = async () => {
    setIsSaving(true);
    setError(null);
    try {
      await updateSavedResearch(item.item_id, {
        private_note: note.trim() || null,
        collection_id: collectionId || null,
      });
      onChanged();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "The saved paper could not be updated.");
    } finally {
      setIsSaving(false);
    }
  };

  const remove = async () => {
    setIsRemoving(true);
    setError(null);
    try {
      await removeSavedResearch(item.item_id);
      onChanged();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "The paper could not be removed from your library.");
      setIsRemoving(false);
    }
  };

  return (
    <article className="saved-research-card">
      <LibraryItemCard item={item} />
      <div className="saved-research-card__controls">
        <label className="field">
          <span className="field__label">Private note</span>
          <textarea className="input" maxLength={2000} value={note} onChange={(event) => setNote(event.target.value)} />
        </label>
        <label className="field">
          <span className="field__label">Collection</span>
          <select className="input" value={collectionId} onChange={(event) => setCollectionId(event.target.value)}>
            <option value="">No collection</option>
            {collections.map((collection) => (
              <option key={collection.collection_id} value={collection.collection_id}>{collection.name}</option>
            ))}
          </select>
        </label>
        <div className="saved-research-card__actions">
          <Button type="button" variant="secondary" disabled={isSaving || isRemoving} onClick={() => void saveChanges()}>
            {isSaving ? "Saving‚Ä¶" : "Save note"}
          </Button>
          <Button type="button" variant="ghost" disabled={isRemoving || isSaving} onClick={() => void remove()}>
            {isRemoving ? "Removing‚Ä¶" : "Remove"}
          </Button>
        </div>
      </div>
      {error && <ErrorState title="Saved item update failed">{error}</ErrorState>}
    </article>
  );
}

function CollectionManager({
  collections,
  onChanged,
}: {
  collections: ResearchCollection[];
  onChanged: () => void;
}) {
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [isSaving, setIsSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!name.trim() || isSaving) return;
    setIsSaving(true);
    setError(null);
    try {
      await createCollection({ name: name.trim(), description: description.trim() || null });
      setName("");
      setDescription("");
      onChanged();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "The collection could not be created.");
    } finally {
      setIsSaving(false);
    }
  };

  const remove = async (collectionId: string) => {
    setError(null);
    try {
      await deleteCollection(collectionId);
      onChanged();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "The collection could not be deleted.");
    }
  };

  return (
    <div className="collection-manager">
      <Card>
        <form className="collection-create-form" onSubmit={(event) => void submit(event)}>
          <h2>Create a private collection</h2>
          <Input inputId="collection-name" label="Name" value={name} onChange={(event) => setName(event.target.value)} maxLength={150} required />
          <label className="field">
            <span className="field__label">Description</span>
            <textarea className="input" maxLength={2000} value={description} onChange={(event) => setDescription(event.target.value)} />
          </label>
          <Button type="submit" disabled={!name.trim() || isSaving}>{isSaving ? "Creating‚Ä¶" : "Create collection"}</Button>
          {error && <p className="field__error" role="alert">{error}</p>}
        </form>
      </Card>
      <Card>
        <div className="collection-list-heading"><h2>Your collections</h2><Badge>{collections.length}</Badge></div>
        {collections.length === 0 ? (
          <EmptyState title="No collections yet">Create a private collection to organize saved papers.</EmptyState>
        ) : (
          <ul className="collection-list">
            {collections.map((collection) => (
              <li key={collection.collection_id}>
                <Link to={`/library/collections/${encodeURIComponent(collection.collection_id)}`}>
                  <strong>{collection.name}</strong>
                  <span>{collection.item_count} {collection.item_count === 1 ? "paper" : "papers"}{collection.description ? ` ¬∑ ${collection.description}` : ""}</span>
                </Link>
                <Button type="button" variant="ghost" onClick={() => void remove(collection.collection_id)}>Delete</Button>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}

export function LibraryPage() {
  const [activeTab, setActiveTab] = useState("catalogue");
  const [query, setQuery] = useState("");
  const [submittedQuery, setSubmittedQuery] = useState("");
  const [identifier, setIdentifier] = useState("");
  const [manualTitle, setManualTitle] = useState("");
  const [items, setItems] = useState<LibraryItem[]>([]);
  const [savedItems, setSavedItems] = useState<SavedResearch[]>([]);
  const [collections, setCollections] = useState<ResearchCollection[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [isAdding, setIsAdding] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [reload, setReload] = useState(0);
  const tabs = [
    { label: "Catalogue", value: "catalogue" },
    { label: "Saved research", value: "saved" },
    { label: "Collections", value: "collections" },
  ];

  useEffect(() => {
    let active = true;
    setIsLoading(true);
    setError(null);
    const load = activeTab === "catalogue"
      ? fetchLibraryItems(submittedQuery).then((result) => { if (active) setItems(result); })
      : activeTab === "saved"
        ? Promise.all([fetchSavedResearch(submittedQuery), fetchCollections()]).then(([saved, savedCollections]) => {
          if (active) {
            setSavedItems(saved);
            setCollections(savedCollections);
          }
        })
        : fetchCollections().then((result) => { if (active) setCollections(result); });
    void load.catch((caught: unknown) => {
      if (active) setError(caught instanceof Error ? caught.message : "The research library is unavailable.");
    }).finally(() => {
      if (active) setIsLoading(false);
    });
    return () => { active = false; };
  }, [activeTab, reload, submittedQuery]);

  const search = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setSubmittedQuery(query.trim());
  };

  const saveManualItem = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!identifier.trim() || isAdding) return;
    setIsAdding(true);
    setError(null);
    setNotice(null);
    try {
      const value = identifier.trim();
      const reference = /^https?:\/\//i.test(value)
        ? { url: value }
        : /^10\.\d{4,9}\//i.test(value) || /^doi:/i.test(value)
          ? { doi: value }
          : { arxiv_id: value };
      await saveResearch({
        ...reference,
        ...(manualTitle.trim() ? { title: manualTitle.trim() } : {}),
      });
      setIdentifier("");
      setManualTitle("");
      setNotice("Research saved to your university library.");
      setActiveTab("saved");
      setReload((current) => current + 1);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "The research could not be saved.");
    } finally {
      setIsAdding(false);
    }
  };

  const refresh = () => setReload((current) => current + 1);

  return (
    <PageLayout section="Library" title="Research library" description="Discover scholarly work, save papers across the university, and organize private notes and collections." path="/library">
      <Card>
        <Tabs items={tabs} value={activeTab} onChange={setActiveTab} label="Library sections" />
        <form className="library-toolbar" onSubmit={search}>
          <Input inputId="library-filter" label={activeTab === "saved" ? "Filter saved research" : "Filter research"} placeholder="Title, author, or abstract" value={query} onChange={(event) => setQuery(event.target.value)} maxLength={200} />
          <Button type="submit" variant="secondary">Search</Button>
        </form>
        {error && <ErrorState title="Library could not be loaded" onRetry={refresh}>{error}</ErrorState>}
        {isLoading ? <LoadingState label="Loading library‚Ä¶" /> : !error && (
          activeTab === "catalogue" ? (
            items.length === 0
              ? <EmptyState title="No research found">Try a different title, author, or abstract search.</EmptyState>
              : <div className="library-item-list">{items.map((item) => <LibraryItemCard key={item.item_id} item={item} onSaved={refresh} />)}</div>
          ) : activeTab === "saved" ? (
            savedItems.length === 0
              ? <EmptyState title="Your saved research will appear here">Save a paper from search or add one using its DOI, arXiv ID, or URL.</EmptyState>
              : <div className="saved-research-list">{savedItems.map((item) => (
                <SavedResearchCard key={item.item_id} item={item} collections={collections} onChanged={refresh} />
              ))}</div>
          ) : <CollectionManager collections={collections} onChanged={refresh} />
        )}
      </Card>
      <Card>
        <form className="manual-save-form" onSubmit={(event) => void saveManualItem(event)}>
          <div>
            <p className="eyebrow">Add a reference</p>
            <h2>Save by DOI, arXiv ID, or URL</h2>
            <p>Existing library records are matched first. A title is required only when adding a new reference.</p>
          </div>
          <Input inputId="manual-research-title" label="Paper title (required for new references)" value={manualTitle} onChange={(event) => setManualTitle(event.target.value)} maxLength={500} />
          <Input inputId="manual-research-identifier" label="DOI, arXiv ID, or HTTP(S) URL" value={identifier} onChange={(event) => setIdentifier(event.target.value)} maxLength={2048} required />
          <Button type="submit" disabled={!identifier.trim() || isAdding}>{isAdding ? "Saving‚Ä¶" : "Save reference"}</Button>
          {notice && <p className="field__help" role="status">{notice}</p>}
          {error && <p className="field__error" role="alert">{error}</p>}
        </form>
      </Card>
    </PageLayout>
  );
}

export function ResearchItemPage() {
  const { itemId = "" } = useParams();
  const [item, setItem] = useState<LibraryItem | null>(null);
  const [alsoSaved, setAlsoSaved] = useState<Array<Awaited<ReturnType<typeof fetchAlsoSaved>>[number]>>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    setIsLoading(true);
    setError(null);
    void Promise.all([fetchLibraryItem(itemId), fetchAlsoSaved(itemId)])
      .then(([researchItem, related]) => {
        if (active) {
          setItem(researchItem);
          setAlsoSaved(related);
        }
      })
      .catch((caught: unknown) => {
        if (active) setError(caught instanceof Error ? caught.message : "Research details are unavailable.");
      })
      .finally(() => { if (active) setIsLoading(false); });
    return () => { active = false; };
  }, [itemId]);

  return (
    <PageLayout section="Library" title={item?.title ?? "Research item"} description="Publication metadata, authorship, citations, and university-wide library activity." path="/library">
      {isLoading ? <LoadingState label="Loading research details‚Ä¶" /> : error ? (
        <ErrorState title="Research details are unavailable">{error}</ErrorState>
      ) : item ? (
        <>
          <LibraryItemCard item={item} />
          {item.abstract && <Card><h2>Abstract</h2><p>{item.abstract}</p></Card>}
          <Card>
            <h2>Members who saved this also saved</h2>
            {alsoSaved.length === 0 ? (
              <EmptyState title="No related saves yet">Recommendations appear as members save papers together.</EmptyState>
            ) : (
              <ul className="also-saved-list">
                {alsoSaved.map((related) => (
                  <li key={related.item_id}>
                    <Link to={`/library/items/${encodeURIComponent(related.item_id)}`}>{related.title}</Link>
                    <span>{related.shared_savers} shared {related.shared_savers === 1 ? "member" : "members"} ¬∑ {related.save_count} university saves</span>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </>
      ) : null}
    </PageLayout>
  );
}

export function CollectionsPage() {
  const [collections, setCollections] = useState<ResearchCollection[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [reload, setReload] = useState(0);
  useEffect(() => {
    let active = true;
    setIsLoading(true);
    setError(null);
    void fetchCollections().then((result) => {
      if (active) setCollections(result);
    }).catch((caught: unknown) => {
      if (active) setError(caught instanceof Error ? caught.message : "Collections are unavailable.");
    }).finally(() => { if (active) setIsLoading(false); });
    return () => { active = false; };
  }, [reload]);
  return (
    <PageLayout section="Library" title="Collections" description="Organize saved research into private collections for projects, courses, and questions." path="/library">
      {isLoading ? <LoadingState label="Loading collections‚Ä¶" /> : error ? (
        <ErrorState title="Collections are unavailable" onRetry={() => setReload((current) => current + 1)}>{error}</ErrorState>
      ) : <CollectionManager collections={collections} onChanged={() => setReload((current) => current + 1)} />}
    </PageLayout>
  );
}

export function CollectionDetailPage() {
  const { collectionId = "" } = useParams();
  const [collection, setCollection] = useState<Awaited<ReturnType<typeof fetchCollection>>["collection"] | null>(null);
  const [items, setItems] = useState<SavedResearch[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [reload, setReload] = useState(0);
  useEffect(() => {
    let active = true;
    setIsLoading(true);
    setError(null);
    void fetchCollection(collectionId).then((result) => {
      if (active) {
        setCollection(result.collection);
        setItems(result.items);
      }
    }).catch((caught: unknown) => {
      if (active) setError(caught instanceof Error ? caught.message : "The collection is unavailable.");
    }).finally(() => { if (active) setIsLoading(false); });
    return () => { active = false; };
  }, [collectionId, reload]);
  return (
    <PageLayout section="Library" title={collection?.name ?? "Collection"} description={collection?.description ?? "Saved papers and private notes in this collection."} path="/library">
      {isLoading ? <LoadingState label="Loading collection‚Ä¶" /> : error ? (
        <ErrorState title="Collection is unavailable">{error}</ErrorState>
      ) : items.length === 0 ? (
        <EmptyState title="This collection is empty">Save papers from your library and assign them to this collection.</EmptyState>
      ) : (
        <div className="saved-research-list">
          {items.map((item) => (
            <SavedResearchCard
              key={item.item_id}
              item={item}
              collections={collection ? [{ ...collection, item_count: items.length }] : []}
              onChanged={() => setReload((current) => current + 1)}
            />
          ))}
        </div>
      )}
    </PageLayout>
  );
}

export function PeoplePage() {
  const [people, setPeople] = useState<Person[]>([]);
  const [departments, setDepartments] = useState<Department[]>([]);
  const [programmes, setProgrammes] = useState<Programme[]>([]);
  const [topics, setTopics] = useState<Topic[]>([]);
  const [followedTopicIds, setFollowedTopicIds] = useState<string[]>([]);
  const [topicSearch, setTopicSearch] = useState("");
  const [query, setQuery] = useState("");
  const [departmentId, setDepartmentId] = useState("");
  const [submittedQuery, setSubmittedQuery] = useState("");
  const [submittedDepartment, setSubmittedDepartment] = useState("");
  const [isLoading, setIsLoading] = useState(true);
  const [canFollow, setCanFollow] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [followPending, setFollowPending] = useState<string | null>(null);
  const [topicPending, setTopicPending] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let active = true;
    setIsLoading(true);
    setError(null);
    const catalogRequest = Promise.all([fetchDepartments(), fetchTopics()]).then(([nextDepartments, nextTopics]) => {
      if (!active) return;
      setDepartments(nextDepartments);
      setTopics(nextTopics);
    }).catch((requestError: unknown) => {
      if (active) setError(requestError instanceof Error ? requestError.message : "The directory catalog could not be loaded.");
    });
    const memberRequest = fetchCurrentAccount().then((current) => {
      if (!current) throw new Error("Authentication required");
      return Promise.all([
        fetchPeople(submittedQuery, submittedDepartment || undefined),
        fetchFollowSummary(),
      ]);
    }).then(([nextPeople, follows]) => {
      if (!active) return;
      setPeople(nextPeople);
      setFollowedTopicIds(follows.topics.map((topic) => topic.topic_id));
      setCanFollow(true);
    }).catch((requestError: unknown) => {
      if (!active) return;
      setCanFollow(false);
      setError(requestError instanceof Error ? requestError.message : "The directory could not be loaded.");
    });
    Promise.all([catalogRequest, memberRequest]).finally(() => {
      if (active) setIsLoading(false);
    });
    return () => {
      active = false;
    };
  }, [submittedQuery, submittedDepartment, attempt]);

  const toggleFollow = async (person: Person) => {
    if (followPending) return;
    const shouldFollow = !person.is_following;
    setFollowPending(person.user_id);
    setError(null);
    try {
      await setPersonFollow(person.user_id, shouldFollow);
      setPeople((current) => current.map((entry) => entry.user_id === person.user_id
        ? { ...entry, is_following: shouldFollow }
        : entry));
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "The follow action failed.");
    } finally {
      setFollowPending(null);
    }
  };

  const toggleTopicFollow = async (topicId: string) => {
    if (topicPending) return;
    const shouldFollow = !followedTopicIds.includes(topicId);
    setTopicPending(topicId);
    setError(null);
    try {
      await setTopicFollow(topicId, shouldFollow);
      setFollowedTopicIds((current) => shouldFollow
        ? [...current, topicId]
        : current.filter((id) => id !== topicId));
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "The topic follow action failed.");
    } finally {
      setTopicPending(null);
    }
  };

  const visibleTopics = topics
    .filter((topic) => topic.name.toLocaleLowerCase().includes(topicSearch.trim().toLocaleLowerCase()))
    .slice(0, 30);

  return (
    <PageLayout section="People" title="Research community" description="Find colleagues by department, expertise, and shared research interests." path="/people">
      <Card>
        <form className="directory-toolbar" onSubmit={(event) => {
          event.preventDefault();
          setSubmittedQuery(query.trim());
          setSubmittedDepartment(departmentId);
        }}>
          <Input
            inputId="people-filter"
            label="Find a researcher"
            placeholder="Name, department, or research interest"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
          />
          <label className="field" htmlFor="people-department">
            <span className="field__label">Department</span>
            <select
              className="input"
              id="people-department"
              value={departmentId}
              onChange={(event) => setDepartmentId(event.target.value)}
            >
              <option value="">All departments</option>
              {departments.map((department) => (
                <option key={department.department_id} value={department.department_id}>{department.name}</option>
              ))}
            </select>
          </label>
          <Button type="submit" disabled={isLoading}>Search people</Button>
        </form>
        {error && (
          <ErrorState
            title={error === "Authentication required" ? "Sign in to browse the directory" : "Directory unavailable"}
            onRetry={() => setAttempt((value) => value + 1)}
          >
            {error === "Authentication required"
              ? <>Sign in from your <Link to="/profile">profile page</Link> to search members and follow researchers or topics.</>
              : error}
          </ErrorState>
        )}
        {isLoading && <LoadingState label="Loading the university directory" />}
        {!isLoading && !error && people.length === 0 && (
          <EmptyState title="No researchers found">Try a different name, department, or research interest.</EmptyState>
        )}
        {!isLoading && !error && people.length > 0 && (
          <div className="directory-results">
            {people.map((person) => (
              <article className="directory-person" key={person.user_id}>
                <div className="directory-person__identity">
                  <span className="profile-card__avatar"><UsersRound size={20} aria-hidden="true" /></span>
                  <div>
                    <h2><Link to={`/people/${person.user_id}`}>{person.full_name}</Link></h2>
                    <p>{person.role}{person.department_name ? ` ¬∑ ${person.department_name}` : ""}</p>
                  </div>
                </div>
                {person.research_interests_text && <p className="directory-person__interests">{person.research_interests_text}</p>}
                {person.interests.length > 0 && (
                  <div className="directory-person__topics">
                    {person.interests.map((interest) => <Badge key={interest.topic_id} tone="teal">{interest.name}</Badge>)}
                  </div>
                )}
                <Button
                  type="button"
                  variant={person.is_following ? "secondary" : "primary"}
                  disabled={followPending !== null}
                  onClick={() => void toggleFollow(person)}
                >
                  {followPending === person.user_id ? "Saving‚Ä¶" : person.is_following ? "Following" : "Follow"}
                </Button>
              </article>
            ))}
          </div>
        )}
      </Card>
      <Card className="topic-directory">
        <div>
          <p className="eyebrow">Topics</p>
          <h2>Follow research areas</h2>
        </div>
        {topics.length > 0 && (
          <Input
            inputId="topic-follow-filter"
            label="Find a topic"
            placeholder="Search research topics"
            value={topicSearch}
            onChange={(event) => setTopicSearch(event.target.value)}
          />
        )}
        {topics.length === 0
          ? <EmptyState title="No research topics are available">Topics will appear here when they are present in the university catalog.</EmptyState>
          : visibleTopics.length === 0
            ? <EmptyState title="No topics match">Try a different research topic name.</EmptyState>
            : <div className="topic-directory__list">
            {visibleTopics.map((topic) => {
              const isFollowing = followedTopicIds.includes(topic.topic_id);
              return (
                <div className="topic-directory__item" key={topic.topic_id}>
                  <div><strong>{topic.name}</strong>{topic.description && <p>{topic.description}</p>}</div>
                  <Button
                    type="button"
                    variant={isFollowing ? "secondary" : "ghost"}
                    disabled={topicPending !== null || !canFollow}
                    onClick={() => void toggleTopicFollow(topic.topic_id)}
                  >
                    {topicPending === topic.topic_id ? "Saving‚Ä¶" : !canFollow ? "Sign in to follow" : isFollowing ? "Following" : "Follow"}
                  </Button>
                </div>
              );
            })}
          </div>}
      </Card>
    </PageLayout>
  );
}

export function PersonDetailPage() {
  const { personId } = useParams();
  const [person, setPerson] = useState<AccountProfile | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let active = true;
    setIsLoading(true);
    setError(null);
    if (!personId) {
      setError("A valid member ID is required.");
      setIsLoading(false);
      return () => {
        active = false;
      };
    }
    fetchPerson(personId).then((result) => {
      if (active) setPerson(result);
    }).catch((requestError: unknown) => {
      if (active) setError(requestError instanceof Error ? requestError.message : "The member profile could not be loaded.");
    }).finally(() => {
      if (active) setIsLoading(false);
    });
    return () => {
      active = false;
    };
  }, [personId, attempt]);

  return (
    <PageLayout section="People" title="Researcher profile" description="A scholarly profile for interests, publications, and collaborations." path="/people">
      {isLoading && <LoadingState label="Loading member profile" />}
      {error && <ErrorState title="Profile unavailable" onRetry={() => setAttempt((value) => value + 1)}>{error}</ErrorState>}
      {person && !error && (
        <div className="profile-layout">
          <Card className="profile-card">
            <div className="profile-card__avatar"><UsersRound size={25} aria-hidden="true" /></div>
            <h2>{person.full_name}</h2>
            <p>{person.role}{person.department_name ? ` ¬∑ ${person.department_name}` : ""}</p>
            {person.bio && <p>{person.bio}</p>}
          </Card>
          <Card className="account-profile-details">
            <h2>Research profile</h2>
            {person.research_interests_text && <p>{person.research_interests_text}</p>}
            {person.interests.length > 0 && (
              <div className="directory-person__topics">
                {person.interests.map((interest) => <Badge key={interest.topic_id} tone="teal">{interest.name}</Badge>)}
              </div>
            )}
            <div className="account-links">
              {person.personal_website && <a href={person.personal_website} target="_blank" rel="noreferrer">Personal website</a>}
              {person.publication_url && <a href={person.publication_url} target="_blank" rel="noreferrer">Publications</a>}
            </div>
          </Card>
        </div>
      )}
    </PageLayout>
  );
}

export function RecommendationsPage() {
  const [recommendations, setRecommendations] = useState<RecommendationsResponse | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);
  const signInRequired = error === "Authentication required" || error === "Invalid or expired session";

  useEffect(() => {
    let active = true;
    setIsLoading(true);
    setError(null);
    fetchRecommendations()
      .then((result) => { if (active) setRecommendations(result); })
      .catch((caught: unknown) => {
        if (active) setError(caught instanceof Error ? caught.message : "Recommendations could not be loaded.");
      })
      .finally(() => { if (active) setIsLoading(false); });
    return () => { active = false; };
  }, [attempt]);

  return (
    <PageLayout section="For you" title="Recommendations" description="Research and connections selected to help move your inquiry forward." path="/recommendations">
      {isLoading ? <LoadingState label="Finding papers and researchers for youÖ" /> : error ? (
        <ErrorState title="Recommendations could not be loaded" onRetry={() => setAttempt((current) => current + 1)}>
          {signInRequired ? <>Sign in from your <Link to="/profile">Profile</Link> to load recommendations for your account.</> : error}
        </ErrorState>
      ) : recommendations ? <>
        <p className="analytics-meta">Updated {new Date(recommendations.generated_at).toLocaleString()} ∑ {recommendations.paper_mode === "cold_start" ? "Cold-start paper ranking" : "Personalized paper ranking"}</p>
      <div className="recommendation-grid">
        <Card>
          <div className="card-heading"><Sparkles size={18} /><h2>Research to explore</h2></div>
          {recommendations.papers.length ? <div className="recommendation-list">{recommendations.papers.map((paper) => (
            <article className="recommendation-item" key={paper.item_id}>
              <h3><Link to={`/library/items/${encodeURIComponent(paper.item_id)}`}>{paper.title}</Link></h3>
              <p>{paper.authors.length ? paper.authors.map((author) => author.full_name).join(", ") : "Author information unavailable"}{paper.year ? ` ∑ ${paper.year}` : ""}</p>
              {paper.abstract && <p>{paper.abstract}</p>}
              <ul>{paper.reasons.map((reason) => <li key={reason}>{reason}</li>)}</ul>
              <div className="assistant-message__section"><SaveToLibraryButton itemId={paper.item_id} /></div>
            </article>
          ))}</div> : <EmptyState title="No paper recommendations">The recommender found no eligible non-synthetic papers for this account.</EmptyState>}
        </Card>
        <Card>
          <div className="card-heading"><UsersRound size={18} /><h2>People to discover</h2></div>
          {recommendations.people.length ? <div className="recommendation-list">{recommendations.people.map((person) => (
            <article className="recommendation-item" key={person.user_id}>
              <h3><Link to={`/people/${encodeURIComponent(person.user_id)}`}>{person.full_name}</Link></h3>
              <p>{person.role}{person.department_name ? ` ∑ ${person.department_name}` : ""}</p>
              {person.research_interests_text && <p>{person.research_interests_text}</p>}
              <ul>{person.reasons.map((reason) => <li key={reason}>{reason}</li>)}</ul>
            </article>
          ))}</div> : <EmptyState title="No researcher suggestions">No additional active members matched this profile.</EmptyState>}
        </Card>
      </div>
      </> : <EmptyState title="No recommendations">The recommendation service returned no data.</EmptyState>}
    </PageLayout>
  );
}

type PeriodFetcher<T> = (period: TrendPeriod) => Promise<T>;

function usePeriodData<T>(period: TrendPeriod, fetcher: PeriodFetcher<T>) {
  const [data, setData] = useState<T | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let active = true;
    setIsLoading(true);
    setError(null);
    fetcher(period)
      .then((result) => {
        if (active) setData(result);
      })
      .catch((caught: unknown) => {
        if (active) {
          setError(caught instanceof Error ? caught.message : "The requested data is unavailable.");
        }
      })
      .finally(() => {
        if (active) setIsLoading(false);
      });

    return () => {
      active = false;
    };
  }, [attempt, fetcher, period]);

  return { data, isLoading, error, retry: () => setAttempt((value) => value + 1) };
}

function TrendPeriodFilter({
  id,
  period,
  onChange,
}: {
  id: string;
  period: TrendPeriod;
  onChange: (period: TrendPeriod) => void;
}) {
  return (
    <div className="trend-period-filter">
      <label htmlFor={id}>Time period</label>
      <select
        id={id}
        className="input"
        value={period}
        onChange={(event) => {
          const value = event.target.value;
          if (value === "7d" || value === "30d" || value === "90d") onChange(value);
        }}
      >
        <option value="7d">Last 7 days</option>
        <option value="30d">Last 30 days</option>
        <option value="90d">Last 90 days</option>
      </select>
    </div>
  );
}

function ActivityChart({ points }: { points: ActivitySeriesPoint[] }) {
  if (points.length === 0) {
    return (
      <EmptyState title="No research activity recorded">
        The selected period contains no eligible search, save, view, click, or discussion activity.
      </EmptyState>
    );
  }

  const maximum = Math.max(1, ...points.map((point) => point.total));
  const labelIndexes = new Set([0, Math.floor((points.length - 1) / 2), points.length - 1]);
  return (
    <div className="activity-chart">
      <div
        className="activity-chart__plot"
        role="img"
        aria-label={`Recorded research activity by day over ${points.length} days; highest day had ${maximum} actions.`}
      >
        {points.map((point) => (
          <div
            className="activity-chart__day"
            key={point.date}
            title={`${point.date}: ${point.total} total; ${point.searches} searches, ${point.saves} saves, ${point.discussions} discussion actions, ${point.views} views, ${point.clicks} clicks`}
            aria-hidden="true"
          >
            <span
              className="activity-chart__bar"
              style={{ height: `${(point.total / maximum) * 100}%` }}
            />
          </div>
        ))}
      </div>
      <ul className="sr-only" aria-label="Daily activity details">
        {points.map((point) => (
          <li key={point.date}>
            {point.date}: {point.total} actions; {point.searches} searches, {point.saves} saves,{" "}
            {point.discussions} discussion actions, {point.views} views, and {point.clicks} clicks.
          </li>
        ))}
      </ul>
      <div className="activity-chart__labels" aria-hidden="true">
        {points.map((point, index) => (
          <span key={point.date}>{labelIndexes.has(index) ? point.date.slice(5) : ""}</span>
        ))}
      </div>
      <p className="activity-chart__caption">
        Daily recorded actions. A detailed UTC date and category breakdown is available to screen readers.
      </p>
    </div>
  );
}

function TopicTrendList({
  topics,
  minimumActivity,
  minimumBaseline,
}: {
  topics: TrendingTopic[];
  minimumActivity: number;
  minimumBaseline: number;
}) {
  if (topics.length === 0) {
    return (
      <EmptyState title="No topic activity recorded">
        Topic trends will appear when searches, saved research, or tagged discussions from non-synthetic activity are recorded.
      </EmptyState>
    );
  }

  return (
    <ol className="topic-trend-list">
      {topics.map((topic, index) => (
        <li className="topic-trend" key={topic.topic_id}>
          <span className="topic-trend__rank">{String(index + 1).padStart(2, "0")}</span>
          <div className="topic-trend__body">
            <div className="topic-trend__heading">
              <h3>{topic.topic_name}</h3>
              {topic.is_sudden_increase ? (
                <Badge tone="teal">Rising</Badge>
              ) : topic.growth_percent === null ? (
                <Badge>Insufficient signal</Badge>
              ) : (
                <Badge tone={topic.growth_percent >= 0 ? "teal" : "neutral"}>
                  {topic.growth_percent >= 0 ? "+" : ""}{topic.growth_percent.toFixed(1)}%
                </Badge>
              )}
            </div>
            <p>
              {topic.activity_counts.searches} searches ¬∑ {topic.activity_counts.saves} saves ¬∑{" "}
              {topic.activity_counts.discussions} discussion actions
            </p>
            {topic.growth_percent === null && (
              <small>
                Growth needs at least {minimumActivity} current and {minimumBaseline} baseline actions.
              </small>
            )}
          </div>
          <strong className="topic-trend__count" aria-label={`${topic.activity_count} activity actions`}>
            {topic.activity_count}
          </strong>
        </li>
      ))}
    </ol>
  );
}

function TrendsPanels({ data }: { data: TrendsResponse }) {
  return (
    <div className="trends-dashboard-grid">
      <Card className="trend-data-card">
        <div className="card-heading"><TrendingUp size={18} /><h2>Trending research topics</h2></div>
        <p className="trend-card__description">
          Ranked by searches, saved items, and tagged discussions in this period.
        </p>
        <TopicTrendList
          topics={data.topics}
          minimumActivity={data.minimum_reliable_activity}
          minimumBaseline={data.minimum_baseline_activity}
        />
      </Card>
      <Card className="trend-data-card">
        <div className="card-heading"><ChartNoAxesCombined size={18} /><h2>Research activity</h2></div>
        <p className="trend-card__description">
          Activity is grouped by UTC day; only recorded non-synthetic activity is included.
        </p>
        <ActivityChart points={data.activity_series} />
      </Card>
    </div>
  );
}

function MonitoringFlags({
  data,
}: {
  data: MonitoringResponse;
}) {
  const flags: Array<
    | { kind: "detected"; value: DetectedActivityFlag }
    | { kind: "stored"; value: StoredActivityFlag }
  > = [
    ...data.detected_flags.map((value) => ({ kind: "detected" as const, value })),
    ...data.stored_flags.map((value) => ({ kind: "stored" as const, value })),
  ];

  return (
    <Card className="monitoring-flags">
      <div className="card-heading"><ShieldAlert size={18} /><h2>Abnormal activity review</h2></div>
      <p className="trend-card__description">
        Flags are informational only; they do not suspend accounts or trigger automatic action.
        Account references are pseudonymous.
      </p>
      {flags.length === 0 ? (
        <EmptyState title="No activity flags in this period">
          No recorded activity met the documented repetition thresholds.
        </EmptyState>
      ) : (
        <ul className="activity-flag-list">
          {flags.map((flag) => {
            const key = flag.kind === "detected" ? `${flag.value.account_ref}-${flag.value.detector_name}-${flag.value.observed_date}` : flag.value.flag_id;
            const detector = flag.value.detector_name === "repeated_search"
              ? "Repeated searches"
              : flag.value.detector_name === "repetitive_post"
                ? "Repetitive posts"
                : flag.value.detector_name.replaceAll("_", " ");
            return (
              <li className="activity-flag" key={key}>
                <div className="activity-flag__heading">
                  <div>
                    <h3>{detector}</h3>
                    <p>Account {flag.value.account_ref}</p>
                  </div>
                  <Badge tone="amber">{flag.kind === "detected" ? "Review suggested" : flag.value.status}</Badge>
                </div>
                <p className="activity-flag__reason">{flag.value.reason}</p>
                {flag.kind === "detected" && (
                  <small>{flag.value.event_count} repeated actions ¬∑ {flag.value.observed_date} UTC ¬∑ no automatic action</small>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </Card>
  );
}

export function TrendsPage() {
  const [period, setPeriod] = useState<TrendPeriod>("7d");
  const trends = usePeriodData(period, fetchTrends);

  return (
    <PageLayout section="Explore" title="Research trends" description="Follow emerging topics and see how scholarly conversations develop over time." path="/trends">
      <div className="trend-toolbar">
        <p>Trends use recorded searches, saves, and tagged discussions. Synthetic fixture activity is excluded.</p>
        <TrendPeriodFilter id="member-trend-period" period={period} onChange={setPeriod} />
      </div>
      {trends.isLoading ? (
        <LoadingState label="Loading research trends‚Ä¶" />
      ) : trends.error ? (
        <ErrorState title="Research trends could not be loaded" onRetry={trends.retry}>
          {trends.error}
        </ErrorState>
      ) : trends.data ? (
        <TrendsPanels data={trends.data} />
      ) : (
        <EmptyState title="No trend data available">The service returned no trend summary.</EmptyState>
      )}
    </PageLayout>
  );
}

type AssistantMode = "ask" | "summarize" | "compare";

function isAssistantMode(value: string): value is AssistantMode {
  return value === "ask" || value === "summarize" || value === "compare";
}

type AssistantAction =
  | { kind: "ask"; question: string }
  | { kind: "summarize"; itemId: string }
  | { kind: "compare"; itemIds: string[] };

type AssistantMessage =
  | { id: string; role: "user"; text: string }
  | { id: string; role: "assistant"; kind: "answer"; result: AssistantAnswerResponse }
  | { id: string; role: "assistant"; kind: "summary"; result: PaperSummaryResponse }
  | { id: string; role: "assistant"; kind: "comparison"; result: PaperComparisonResponse };

let assistantMessageSequence = 0;

function nextAssistantMessageId(): string {
  assistantMessageSequence += 1;
  return `assistant-message-${Date.now()}-${assistantMessageSequence}`;
}

function AssistantReferenceCard({
  citation,
  checked,
  disabled,
  onToggle,
  onSummarize,
}: {
  citation: AssistantCitation;
  checked?: boolean;
  disabled?: boolean;
  onToggle?: (checked: boolean) => void;
  onSummarize?: () => void;
}) {
  const checkboxId = `assistant-compare-${citation.item_id}`;
  return (
    <article className="assistant-reference">
      <div className="assistant-reference__body">
        <div className="assistant-reference__badges">
          <Badge tone="navy">{citation.source_ref}</Badge>
          <Badge tone="teal">Abstract evidence</Badge>
          {citation.year !== null && <Badge>{citation.year}</Badge>}
        </div>
        <h4>{citation.title}</h4>
        <p>{citation.authors.length ? citation.authors.join(", ") : "Author information unavailable"}</p>
        {citation.url && (
          <a href={citation.url} target="_blank" rel="noreferrer">
            Open original source <ArrowUpRight size={13} aria-hidden="true" />
          </a>
        )}
      </div>
      {(onSummarize || onToggle) && (
        <div className="assistant-reference__actions">
          {onSummarize && (
            <Button
              variant="secondary"
              disabled={disabled}
              onClick={onSummarize}
            >
              <FileText size={14} aria-hidden="true" /> Summarize
            </Button>
          )}
          {onToggle && (
            <label className="assistant-compare-select" htmlFor={checkboxId}>
              <input
                id={checkboxId}
                type="checkbox"
                checked={checked}
                disabled={disabled}
                onChange={(event) => onToggle(event.currentTarget.checked)}
              />
              Compare
            </label>
          )}
        </div>
      )}
    </article>
  );
}

function AssistantCitationList({
  citations,
  disabled,
  selectedIds,
  onToggle,
  onSummarize,
}: {
  citations: AssistantCitation[];
  disabled?: boolean;
  selectedIds?: string[];
  onToggle?: (citation: AssistantCitation, checked: boolean) => void;
  onSummarize?: (citation: AssistantCitation) => void;
}) {
  return (
    <div className="assistant-reference-list">
      {citations.map((citation) => (
        <AssistantReferenceCard
          key={`${citation.item_id}-${citation.source_ref}`}
          citation={citation}
          checked={selectedIds?.includes(citation.item_id)}
          disabled={
            disabled ||
            Boolean(onToggle) &&
              !selectedIds?.includes(citation.item_id) &&
              (selectedIds?.length ?? 0) >= 4
          }
          onToggle={onToggle ? (checked) => onToggle(citation, checked) : undefined}
          onSummarize={onSummarize ? () => onSummarize(citation) : undefined}
        />
      ))}
    </div>
  );
}

function AssistantMessageCard({ message }: { message: AssistantMessage }) {
  if (message.role === "user") {
    return <article className="assistant-message assistant-message--user">{message.text}</article>;
  }
  if (message.kind === "answer") {
    const { result } = message;
    return (
      <article className="assistant-message assistant-message--assistant">
        <div className="assistant-message__answer">{result.answer}</div>
        {result.insufficient_evidence && (
          <Badge tone="amber">Evidence is insufficient for a confident answer</Badge>
        )}
        {result.retrieved_passages.length > 0 && (
          <section className="assistant-message__section" aria-label="Retrieved evidence passages">
            <h3>Retrieved evidence</h3>
            <div className="assistant-evidence-list">
              {result.retrieved_passages.map((passage) => (
                <article className="assistant-evidence assistant-reference" key={`${passage.item_id}-${passage.source_ref}`}>
                  <div className="assistant-reference__badges">
                    <Badge tone="navy">{passage.source_ref}</Badge>
                    {passage.year !== null && <Badge>{passage.year}</Badge>}
                  </div>
                  <h4><Link to={`/library/items/${encodeURIComponent(passage.item_id)}`}>{passage.title}</Link></h4>
                  <p>{passage.excerpt}{passage.truncated ? "Ö" : ""}</p>
                  <small>Retrieved from the stored abstract.</small>
                </article>
              ))}
            </div>
          </section>
        )}
        {result.citations.length > 0 && (
          <section className="assistant-message__section" aria-label="Cited research">
            <h3>Referenced research</h3>
            <AssistantCitationList citations={result.citations} />
          </section>
        )}
        {result.research_gap_suggestions.length > 0 && (
          <section className="assistant-gap-suggestions">
            <h3>Potential research gaps to explore</h3>
            <p>These are assistant-generated suggestions, not established findings from the cited papers.</p>
            <ul>{result.research_gap_suggestions.map((gap, index) => <li key={`${index}-${gap}`}>{gap}</li>)}</ul>
          </section>
        )}
      </article>
    );
  }
  if (message.kind === "summary") {
    const { summary, citation, evidence_note: evidenceNote } = message.result;
    const sections = [
      ["Research objective", summary.research_objective],
      ["Problem addressed", summary.problem_addressed],
      ["Methodology", summary.methodology],
      ["Main findings", summary.main_findings],
      ["Limitations", summary.limitations],
    ];
    return (
      <article className="assistant-message assistant-message--assistant">
        <h3>Paper summary</h3>
        <dl className="assistant-summary-grid">
          {sections.map(([label, content]) => (
            <div key={label}><dt>{label}</dt><dd>{content}</dd></div>
          ))}
        </dl>
        <section className="assistant-gap-suggestions">
          <h4>Potential future research suggestions</h4>
          {summary.potential_future_research.length ? (
            <ul>{summary.potential_future_research.map((item, index) => <li key={`${index}-${item}`}>{item}</li>)}</ul>
          ) : <p>No suggestions were returned.</p>}
        </section>
        <p className="assistant-evidence-note">{evidenceNote}</p>
        <AssistantCitationList citations={[citation]} />
      </article>
    );
  }
  const { comparison, citations, evidence_note: evidenceNote } = message.result;
  const comparisonSections = [
    ["Objectives", comparison.objectives],
    ["Methodologies", comparison.methodologies],
    ["Datasets", comparison.datasets],
    ["Findings", comparison.findings],
    ["Limitations", comparison.limitations],
    ["Contributions", comparison.contributions],
  ];
  return (
    <article className="assistant-message assistant-message--assistant">
      <h3>Paper comparison</h3>
      <dl className="assistant-summary-grid">
        {comparisonSections.map(([label, content]) => (
          <div key={label}><dt>{label}</dt><dd>{content}</dd></div>
        ))}
      </dl>
      <section className="assistant-gap-suggestions">
        <h4>Information unavailable in the abstracts</h4>
        {comparison.unavailable_information.length ? (
          <ul>{comparison.unavailable_information.map((item, index) => <li key={`${index}-${item}`}>{item}</li>)}</ul>
        ) : <p>No additional unavailable fields were identified.</p>}
      </section>
      <p className="assistant-evidence-note">{evidenceNote}</p>
      <AssistantCitationList citations={citations} />
    </article>
  );
}

export function AssistantPage() {
  const [mode, setMode] = useState<AssistantMode>("ask");
  const [question, setQuestion] = useState("");
  const [messages, setMessages] = useState<AssistantMessage[]>([]);
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [retryAction, setRetryAction] = useState<AssistantAction | null>(null);

  const citations = messages.flatMap((message) =>
    message.role === "assistant" && message.kind === "answer" ? message.result.citations : [],
  );
  const uniqueCitations = citations.filter(
    (citation, index) => citations.findIndex((item) => item.item_id === citation.item_id) === index,
  );

  const runAction = async (action: AssistantAction) => {
    setIsLoading(true);
    setError(null);
    setRetryAction(action);
    try {
      if (action.kind === "ask") {
        const result = await askResearchAssistant(action.question);
        setMessages((current) => [...current, {
          id: nextAssistantMessageId(),
          role: "assistant",
          kind: "answer",
          result,
        }]);
      } else if (action.kind === "summarize") {
        const result = await summarizeResearchPaper(action.itemId);
        setMessages((current) => [...current, {
          id: nextAssistantMessageId(),
          role: "assistant",
          kind: "summary",
          result,
        }]);
      } else {
        const result = await compareResearchPapers(action.itemIds);
        setMessages((current) => [...current, {
          id: nextAssistantMessageId(),
          role: "assistant",
          kind: "comparison",
          result,
        }]);
      }
      setRetryAction(null);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "The research assistant is unavailable.");
    } finally {
      setIsLoading(false);
    }
  };

  const submitQuestion = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const trimmedQuestion = question.trim();
    if (!trimmedQuestion || isLoading) return;
    setMessages((current) => [...current, {
      id: nextAssistantMessageId(),
      role: "user",
      text: trimmedQuestion,
    }]);
    setQuestion("");
    void runAction({ kind: "ask", question: trimmedQuestion });
  };

  const requestSummary = (citation: AssistantCitation) => {
    const action: AssistantAction = { kind: "summarize", itemId: citation.item_id };
    setMessages((current) => [...current, {
      id: nextAssistantMessageId(),
      role: "user",
      text: `Summarize ‚Äú${citation.title}‚Äù`,
    }]);
    void runAction(action);
  };

  const requestComparison = () => {
    const chosen = uniqueCitations.filter((citation) => selectedIds.includes(citation.item_id));
    if (chosen.length < 2 || isLoading) return;
    const action: AssistantAction = {
      kind: "compare",
      itemIds: chosen.map((citation) => citation.item_id),
    };
    setMessages((current) => [...current, {
      id: nextAssistantMessageId(),
      role: "user",
      text: `Compare ${chosen.length} selected papers`,
    }]);
    void runAction(action);
  };

  const toggleComparisonPaper = (citation: AssistantCitation, checked: boolean) => {
    setSelectedIds((current) => checked
      ? current.includes(citation.item_id) || current.length >= 4 ? current : [...current, citation.item_id]
      : current.filter((itemId) => itemId !== citation.item_id));
  };

  return (
    <PageLayout section="Research tools" title="Research Assistant" description="Explore research with answers grounded in indexed abstracts and transparent citations." path="/assistant">
      <Card className="assistant-workspace">
        <div className="assistant-welcome">
          <div className="assistant-welcome__icon"><Sparkles size={20} aria-hidden="true" /></div>
          <p className="eyebrow">A grounded research companion</p>
          <h2>Begin with a question.</h2>
          <p>Answers, summaries, and comparisons use stored metadata and abstracts only. No full-text papers are currently available to this service.</p>
        </div>
        <div className="assistant-session-heading">
          <p>Conversation history stays in this browser session and is not saved to the database.</p>
          {messages.length > 0 && (
            <Button
              variant="ghost"
              disabled={isLoading}
              onClick={() => {
                setMessages([]);
                setSelectedIds([]);
                setError(null);
                setRetryAction(null);
              }}
            >
              Clear session
            </Button>
          )}
        </div>
        <Tabs
          label="Research assistant tools"
          items={[
            { label: "Ask a question", value: "ask" },
            { label: "Summarize a paper", value: "summarize" },
            { label: "Compare papers", value: "compare" },
          ]}
          value={mode}
          onChange={(value) => {
            if (isAssistantMode(value)) setMode(value);
          }}
        />
        {mode === "ask" ? (
          <>
            <div className="assistant-suggestions">
              <p className="eyebrow">Suggested questions</p>
              <div>
                {[
                  "What does recent research say about machine learning in healthcare?",
                  "What limitations are discussed in research on large language models?",
                  "Which research gaps could be explored in trustworthy AI?",
                ].map((suggestion) => (
                  <button
                    className="assistant-suggestion"
                    key={suggestion}
                    type="button"
                    disabled={isLoading}
                    onClick={() => setQuestion(suggestion)}
                  >
                    {suggestion}
                  </button>
                ))}
              </div>
            </div>
            <form className="assistant-question-form" onSubmit={submitQuestion}>
              <label className="field__label" htmlFor="assistant-question">Your research question</label>
              <textarea
                id="assistant-question"
                className="input assistant-input"
                placeholder="Ask a question about a research topic‚Ä¶"
                value={question}
                maxLength={500}
                onChange={(event) => setQuestion(event.currentTarget.value)}
                disabled={isLoading}
              />
              <div className="assistant-workspace__footer">
                <span>Only retrieved, non-synthetic paper abstracts are supplied as evidence.</span>
                <Button type="submit" disabled={!question.trim() || isLoading}>
                  <Send size={14} aria-hidden="true" /> Ask the assistant
                </Button>
              </div>
            </form>
          </>
        ) : (
          <div className="assistant-tool-panel">
            <div>
              <p className="eyebrow">{mode === "summarize" ? "Abstract-grounded summaries" : "Evidence-based comparison"}</p>
              <h3>{mode === "summarize" ? "Choose a referenced paper to summarize." : "Select two to four referenced papers to compare."}</h3>
              <p>Paper choices come only from sources returned in this session‚Äôs assistant answers.</p>
            </div>
            {mode === "compare" && (
              <Button
                disabled={selectedIds.filter((itemId) => uniqueCitations.some((citation) => citation.item_id === itemId)).length < 2 || isLoading}
                onClick={requestComparison}
              >
                Compare selected papers
              </Button>
            )}
          </div>
        )}

        {error && (
          <ErrorState
            title="Research assistant request failed"
            onRetry={retryAction ? () => void runAction(retryAction) : undefined}
          >
            {error}
          </ErrorState>
        )}
        {isLoading && <LoadingState label="Retrieving research and preparing a grounded response‚Ä¶" />}

        {mode !== "ask" && (
          uniqueCitations.length ? (
            <AssistantCitationList
              citations={uniqueCitations}
              disabled={isLoading}
              selectedIds={selectedIds}
              onToggle={mode === "compare" ? toggleComparisonPaper : undefined}
              onSummarize={mode === "summarize" ? requestSummary : undefined}
            />
          ) : (
            <EmptyState title="No referenced papers yet">
              Ask a research question first. Papers cited in the answer will be available here.
            </EmptyState>
          )
        )}

        {messages.length > 0 && (
          <section className="assistant-conversation" aria-label="Conversation history" aria-live="polite">
            {messages.map((message) => <AssistantMessageCard key={message.id} message={message} />)}
          </section>
        )}
        {messages.length === 0 && !isLoading && (
          <EmptyState title="Your session is ready">
            Ask a question to retrieve real research records. Responses are not generated from fabricated results.
          </EmptyState>
        )}
        <p className="assistant-session-note">
          <RotateCcw size={13} aria-hidden="true" />
          Session-only conversation ¬∑ citations link to original research records where available
        </p>
      </Card>
    </PageLayout>
  );
}

export function ProfilePage() {
  const [account, setAccount] = useState<AccountProfile | null>(null);
  const [departments, setDepartments] = useState<Department[]>([]);
  const [programmes, setProgrammes] = useState<Programme[]>([]);
  const [topics, setTopics] = useState<Topic[]>([]);
  const [profileDraft, setProfileDraft] = useState<ProfileUpdate>({});
  const [authMode, setAuthMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [role, setRole] = useState<"student" | "faculty" | "researcher">("student");
  const [departmentId, setDepartmentId] = useState("");
  const [isLoading, setIsLoading] = useState(true);
  const [isSaving, setIsSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let active = true;
    setIsLoading(true);
    setError(null);
    Promise.all([fetchCurrentAccount(), fetchDepartments(), fetchTopics()]).then(async ([current, nextDepartments, nextTopics]) => {
      if (!active) return;
      setAccount(current);
      setDepartments(nextDepartments);
      setTopics(nextTopics);
      if (current?.department_id) {
  const nextProgrammes = await fetchProgrammes(current.department_id);
  if (!active) return;
  setProgrammes(nextProgrammes);
}
      if (current) {
        setProfileDraft({
          full_name: current.full_name,
department_id: current.department_id,
programme_id: current.programme_id,
bio: current.bio,
          profile_image_url: current.profile_image_url,
          personal_website: current.personal_website,
          publication_url: current.publication_url,
          research_interests_text: current.research_interests_text,
          topic_ids: current.interests.map((interest) => interest.topic_id),
        });
      }
    }).catch((requestError: unknown) => {
      if (active) setError(requestError instanceof Error ? requestError.message : "Account information could not be loaded.");
    }).finally(() => {
      if (active) setIsLoading(false);
    });
    return () => {
      active = false;
    };
  }, [attempt]);

  const submitAuth = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setIsSaving(true);
    setError(null);
    setNotice(null);
    try {
      const signedIn = authMode === "login"
        ? await loginAccount(email, password)
        : await registerAccount({
          email,
          password,
          role,
          full_name: fullName,
          department_id: departmentId || null,
        });
      setAccount(signedIn);
      setProfileDraft({
        full_name: signedIn.full_name,
        department_id: signedIn.department_id,
        bio: signedIn.bio,
        profile_image_url: signedIn.profile_image_url,
        personal_website: signedIn.personal_website,
        publication_url: signedIn.publication_url,
        research_interests_text: signedIn.research_interests_text,
        topic_ids: signedIn.interests.map((interest) => interest.topic_id),
      });
      setNotice(authMode === "login" ? "You are signed in." : "Your account has been created.");
      setPassword("");
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "The account request failed.");
    } finally {
      setIsSaving(false);
    }
  };

  const saveProfile = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setIsSaving(true);
    setError(null);
    setNotice(null);
    try {
      const updated = await updateAccountProfile(profileDraft);
      setAccount(updated);
      setProfileDraft({
        full_name: updated.full_name,
department_id: updated.department_id,
programme_id: updated.programme_id,
bio: updated.bio,
        profile_image_url: updated.profile_image_url,
        personal_website: updated.personal_website,
        publication_url: updated.publication_url,
        research_interests_text: updated.research_interests_text,
        topic_ids: updated.interests.map((interest) => interest.topic_id),
      });
      setNotice("Profile changes saved.");
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "The profile could not be saved.");
    } finally {
      setIsSaving(false);
    }
  };

  const signOut = async () => {
    setIsSaving(true);
    setError(null);
    try {
      await logoutAccount();
      setAccount(null);
      setProfileDraft({});
      setNotice("You are signed out.");
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Sign out failed.");
    } finally {
      setIsSaving(false);
    }
  };

  const updateDraft = <K extends keyof ProfileUpdate>(field: K, value: ProfileUpdate[K]) => {
    setProfileDraft((current) => ({ ...current, [field]: value }));
  };

  const toggleTopic = (topicId: string) => {
    const selected = profileDraft.topic_ids ?? [];
    updateDraft("topic_ids", selected.includes(topicId)
      ? selected.filter((id) => id !== topicId)
      : [...selected, topicId]);
  };

  return (
    <PageLayout section="Workspace" title="Your profile" description="A profile for sharing research interests, affiliation, and scholarly work." path="/profile">
      {error && <ErrorState title="Account action failed" onRetry={() => setAttempt((value) => value + 1)}>{error}</ErrorState>}
      {notice && <p className="account-notice" role="status">{notice}</p>}
      {isLoading && <LoadingState label="Loading account" />}
      {!isLoading && !account && (
        <Card className="account-card">
          <div className="account-auth-heading">
            <div>
              <p className="eyebrow">{authMode === "login" ? "Welcome back" : "Join your research community"}</p>
              <h2>{authMode === "login" ? "Sign in to your account" : "Create a member account"}</h2>
            </div>
            <Button type="button" variant="ghost" onClick={() => {
              setAuthMode((mode) => mode === "login" ? "register" : "login");
              setError(null);
            }}>
              {authMode === "login" ? "Create account" : "I already have an account"}
            </Button>
          </div>
          <form className="account-form" onSubmit={submitAuth}>
            {authMode === "register" && (
              <>
                <Input inputId="register-name" label="Full name" autoComplete="name" required maxLength={150} value={fullName} onChange={(event) => setFullName(event.target.value)} />
                <label className="field" htmlFor="register-role">
                  <span className="field__label">Role</span>
                  <select className="input" id="register-role" value={role} onChange={(event) => setRole(event.target.value as typeof role)}>
                    <option value="student">Student</option>
                    <option value="faculty">Faculty</option>
                    <option value="researcher">Researcher</option>
                  </select>
                </label>
                <label className="field" htmlFor="register-department">
                  <span className="field__label">Department</span>
                  <select className="input" id="register-department" value={departmentId} onChange={(event) => setDepartmentId(event.target.value)}>
                    <option value="">Choose later</option>
                    {departments.map((department) => <option key={department.department_id} value={department.department_id}>{department.name}</option>)}
                  </select>
                </label>
              </>
            )}
            <Input inputId="account-email" label="University email" type="email" autoComplete="email" required maxLength={255} value={email} onChange={(event) => setEmail(event.target.value)} />
            <Input
              inputId="account-password"
              label="Password"
              type="password"
              autoComplete={authMode === "login" ? "current-password" : "new-password"}
              required
              minLength={authMode === "register" ? 12 : 1}
              maxLength={128}
              helpText={authMode === "register" ? "Use at least 12 characters." : undefined}
              value={password}
              onChange={(event) => setPassword(event.target.value)}
            />
            <Button type="submit" disabled={isSaving}>{isSaving ? "Please wait‚Ä¶" : authMode === "login" ? "Sign in" : "Create account"}</Button>
          </form>
        </Card>
        )}

      {!isLoading && account && (
        <div className="profile-layout">
          <Card className="profile-card">
            <div className="profile-card__avatar">
              <UsersRound size={25} aria-hidden="true" />
            </div>
            <h2>{account.full_name}</h2>
            <p>{account.role}</p>
<p>{account.department_name ?? "No academic school selected"}</p>
<p>{account.programme_name ?? "No programme selected"}</p>
            <p className="muted-copy">{account.email}</p>
            <Button
              type="button"
              variant="secondary"
              disabled={isSaving}
              onClick={() => void signOut()}
            >
              Sign out
            </Button>
          </Card>

          <Card className="account-card">
            <h2>Edit research profile</h2>
            <form className="account-form" onSubmit={saveProfile}>
              <Input
                inputId="profile-name"
                label="Full name"
                required
                maxLength={150}
                value={profileDraft.full_name ?? ""}
                onChange={(event) =>
                  updateDraft("full_name", event.target.value)
                }
              />

              <label className="field" htmlFor="profile-department">
                <span className="field__label">Academic School</span>
                <select
                  className="input"
                  id="profile-department"
                  value={profileDraft.department_id ?? ""}
                  onChange={async (event) => {
                    const id = event.target.value || null;

                    updateDraft("department_id", id);
                    updateDraft("programme_id", null);
                    setProgrammes([]);

                    if (id) {
                      try {
                        const result = await fetchProgrammes(id);
                        setProgrammes(result);
                      } catch (requestError) {
                        setError(
                          requestError instanceof Error
                            ? requestError.message
                            : "Could not load programmes.",
                        );
                      }
                    }
                  }}
                >
                  <option value="">No school selected</option>
                  {departments.map((department) => (
                    <option
                      key={department.department_id}
                      value={department.department_id}
                    >
                      {department.name}
                    </option>
                  ))}
                </select>
              </label>

              <label className="field" htmlFor="profile-programme">
                <span className="field__label">Programme</span>
                <select
                  className="input"
                  id="profile-programme"
                  value={profileDraft.programme_id ?? ""}
                  onChange={(event) =>
                    updateDraft("programme_id", event.target.value || null)
                  }
                  disabled={
                    !profileDraft.department_id || programmes.length === 0
                  }
                >
                  <option value="">Choose your programme</option>
                  {programmes.map((programme) => (
                    <option
                      key={programme.programme_id}
                      value={programme.programme_id}
                    >
                      {programme.name}
                    </option>
                  ))}
                </select>
              </label>

              <label className="field" htmlFor="profile-bio">
                <span className="field__label">Biography</span>
                <textarea
                  className="input account-textarea"
                  id="profile-bio"
                  maxLength={2000}
                  value={profileDraft.bio ?? ""}
                  onChange={(event) =>
                    updateDraft("bio", event.target.value || null)
                  }
                />
              </label>

              <label className="field" htmlFor="profile-interests">
                <span className="field__label">Research interests</span>
                <textarea
                  className="input account-textarea"
                  id="profile-interests"
                  maxLength={2000}
                  value={profileDraft.research_interests_text ?? ""}
                  onChange={(event) =>
                    updateDraft(
                      "research_interests_text",
                      event.target.value || null,
                    )
                  }
                />
              </label>

              <Input
                inputId="profile-image"
                label="Profile image URL"
                type="url"
                value={profileDraft.profile_image_url ?? ""}
                onChange={(event) =>
                  updateDraft("profile_image_url", event.target.value || null)
                }
              />

              <Input
                inputId="profile-website"
                label="Personal website"
                type="url"
                value={profileDraft.personal_website ?? ""}
                onChange={(event) =>
                  updateDraft("personal_website", event.target.value || null)
                }
              />

              <Input
                inputId="profile-publications"
                label="Publications URL"
                type="url"
                value={profileDraft.publication_url ?? ""}
                onChange={(event) =>
                  updateDraft("publication_url", event.target.value || null)
                }
              />

              <fieldset className="account-topics">
                <legend>Research topics</legend>
                {topics.length === 0 && (
                  <p className="muted-copy">No topics are available yet.</p>
                )}
                {topics.map((topic) => (
                  <label key={topic.topic_id}>
                    <input
                      type="checkbox"
                      checked={(profileDraft.topic_ids ?? []).includes(
                        topic.topic_id,
                      )}
                      onChange={() => toggleTopic(topic.topic_id)}
                    />
                    <span>{topic.name}</span>
                  </label>
                ))}
              </fieldset>

              <Button type="submit" disabled={isSaving}>
                {isSaving ? "Saving‚Ä¶" : "Save profile"}
              </Button>
            </form>
          </Card>
        </div>
      )}
    </PageLayout>
  );
}
const ingestionRunLabels = {
  ingest: "Research ingest",
  transform: "Transform",
  warehouse_export: "Warehouse export",
} as const;

function ingestionStatusTone(status: IngestionRun["status"]): "neutral" | "teal" | "amber" | "navy" {
  if (status === "success") return "teal";
  if (status === "running") return "navy";
  if (status === "failed" || status === "partial") return "amber";
  return "neutral";
}

function formatIngestionDate(value: string | null): string {
  return value ? new Date(value).toLocaleString() : "Not completed";
}

function RawRecordCounts({ counts }: { counts: IngestionRawRecordCounts }) {
  return (
    <div className="ingestion-raw-counts">
      <span>Raw response pages</span>
      <Badge tone="teal">{counts.processed} processed</Badge>
      <Badge tone={counts.pending > 0 ? "amber" : "neutral"}>{counts.pending} pending</Badge>
      <Badge tone={counts.failed > 0 ? "amber" : "neutral"}>{counts.failed} failed</Badge>
      <Badge>{counts.skipped} skipped</Badge>
    </div>
  );
}

function IngestionRunCard({ run }: { run: IngestionRun }) {
  const processed = run.records_inserted + run.records_updated;
  return (
    <Card className="ingestion-run" key={run.run_id}>
      <div className="ingestion-run__header">
        <div>
          <p className="eyebrow">{ingestionRunLabels[run.run_type]}</p>
          <h3>{run.source_name ?? "Platform pipeline"}</h3>
          {run.pipeline_name && <code>{run.pipeline_name}</code>}
        </div>
        <Badge tone={ingestionStatusTone(run.status)}>{run.status}</Badge>
      </div>
      <div className="ingestion-run__times">
        <span>Started {formatIngestionDate(run.started_at)}</span>
        <span>Completed {formatIngestionDate(run.completed_at)}</span>
      </div>
      <div className="ingestion-run__metrics">
        <span><strong>{run.records_fetched}</strong>Fetched</span>
        <span><strong>{processed}</strong>Processed</span>
        <span><strong>{run.records_inserted}</strong>Inserted</span>
        <span><strong>{run.records_updated}</strong>Updated</span>
      </div>
      <RawRecordCounts counts={run.raw_records} />
      {run.watermark && <p className="ingestion-run__watermark">Watermark: {run.watermark}</p>}
      {run.error_message && (
        <p className="ingestion-run__error" role="alert">{run.error_message}</p>
      )}
    </Card>
  );
}

function IngestionSourceCard({ source }: { source: IngestionSource }) {
  return (
    <Card className="source-card">
      <div className="source-card__mark"><Database size={19} aria-hidden="true" /></div>
      <div className="source-card__details">
        <h3>{source.source_name}</h3>
        <p>
          {source.source_type.toUpperCase()} connector
          {source.latest_run?.pipeline_name ? ` ¬∑ ${source.latest_run.pipeline_name}` : ""}
        </p>
        {source.base_url && <code className="source-card__url">{source.base_url}</code>}
        {source.latest_run && (
          <p className="source-card__last-run">
            Last execution: {source.latest_run.status} ¬∑ {formatIngestionDate(source.latest_run.started_at)}
          </p>
        )}
      </div>
      <div className="source-card__status">
        <Badge tone="navy">Registered</Badge>
        <Badge tone={source.is_active ? "teal" : "amber"}>
          {source.is_active ? "Active" : "Inactive"}
        </Badge>
      </div>
      <RawRecordCounts counts={source.raw_records} />
    </Card>
  );
}

export function AdminIngestionPage() {
  const [status, setStatus] = useState<IngestionStatusResponse | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadStatus = async () => {
    setIsLoading(true);
    setError(null);
    try {
      setStatus(await fetchIngestionStatus());
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Ingestion status is unavailable.");
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    void loadStatus();
  }, []);

  const activeRuns = status?.runs.filter((run) => run.status === "running") ?? [];

  return (
    <PageLayout section="Administration" title="Research ingestion" description="Review external research sources and ingestion activity." path="/admin/ingestion">
      {isLoading ? (
        <LoadingState label="Loading ingestion status‚Ä¶" />
      ) : error ? (
        <ErrorState title="Ingestion status could not be loaded" onRetry={() => void loadStatus()}>
          {error}
        </ErrorState>
      ) : status ? (
        <>
          <p className="ingestion-readonly-note">
            Read-only operational status. Ingestion execution controls are unavailable because authentication is not implemented.
          </p>
          <section className="section-block">
            <div className="section-heading">
              <div>
                <p className="eyebrow">Source connectors</p>
                <h2>External research sources</h2>
              </div>
              <Badge tone="navy">
                {status.sources.length} registered {status.sources.length === 1 ? "source" : "sources"}
              </Badge>
            </div>
            {status.sources.length > 0 ? (
              <div className="source-grid">
                {status.sources.map((source) => (
                  <IngestionSourceCard key={source.source_name} source={source} />
                ))}
              </div>
            ) : (
              <Card>
                <EmptyState title="No sources are registered">
                  No ingestion source records are available in PostgreSQL.
                </EmptyState>
              </Card>
            )}
          </section>
          <Card className="ingestion-progress">
            <div className="card-heading"><Activity size={18} /><h2>Pipeline activity</h2></div>
            <RawRecordCounts counts={status.raw_records} />
            {activeRuns.length > 0 ? (
              <div className="ingestion-run-list">
                {activeRuns.map((run) => <IngestionRunCard key={run.run_id} run={run} />)}
              </div>
            ) : (
              <EmptyState title="No pipeline run is active">
                The recorded run status does not show any ingestion, transform, or export currently running.
              </EmptyState>
            )}
          </Card>
          <Card className="ingestion-history">
            <div className="card-heading"><Activity size={18} /><h2>Recent pipeline runs</h2></div>
            {status.runs.length > 0 ? (
              <div className="ingestion-run-list">
                {status.runs.map((run) => <IngestionRunCard key={run.run_id} run={run} />)}
              </div>
            ) : (
              <EmptyState title="No run history recorded">
                The ingestion run table does not contain any executions yet.
              </EmptyState>
            )}
          </Card>
        </>
      ) : (
        <EmptyState title="No ingestion status available">
          The service returned no source or run information.
        </EmptyState>
      )}
    </PageLayout>
  );
}

export function AdminMonitoringPage() {
  const [period, setPeriod] = useState<TrendPeriod>("7d");
  const trends = usePeriodData(period, fetchTrends);
  const monitoring = usePeriodData(period, fetchMonitoring);
  const isLoading = trends.isLoading || monitoring.isLoading;
  const error = trends.error ?? monitoring.error;

  return (
    <PageLayout section="Administration" title="Trends and monitoring" description="Review recorded research activity, topic growth, and informational abnormal-activity signals." path="/admin/monitoring">
      <div className="trend-toolbar">
        <p>All trend counts exclude synthetic users and marked evaluation fixtures.</p>
        <TrendPeriodFilter id="admin-trend-period" period={period} onChange={setPeriod} />
      </div>
      {isLoading ? (
        <LoadingState label="Loading trends and monitoring‚Ä¶" />
      ) : error ? (
        <ErrorState title="Monitoring data could not be loaded" onRetry={() => {
          trends.retry();
          monitoring.retry();
        }}>
          {error}
        </ErrorState>
      ) : trends.data && monitoring.data ? (
        <>
          <TrendsPanels data={trends.data} />
          <MonitoringFlags data={monitoring.data} />
        </>
      ) : (
        <EmptyState title="No monitoring data available">The services returned no trend or monitoring summary.</EmptyState>
      )}
    </PageLayout>
  );
}

function AnalyticsNumber({ value }: { value: number | null | undefined }) {
  return <strong>{typeof value === "number" ? value.toLocaleString() : "ó"}</strong>;
}

function AnalyticsBars({ rows, labelKey, valueKey }: { rows: Array<Record<string, unknown>>; labelKey: string; valueKey: string }) {
  const values = rows.map((row) => Number(row[valueKey] ?? 0));
  const max = Math.max(1, ...values);
  if (!rows.length) return <p className="analytics-muted">No records for the selected filters.</p>;
  return <div className="analytics-bars">
    {rows.map((row, index) => {
      const value = Number(row[valueKey] ?? 0);
      return <div className="analytics-bar-row" key={`${String(row[labelKey] ?? index)}-${index}`}>
        <span title={String(row[labelKey] ?? "ó")}>{String(row[labelKey] ?? "ó")}</span>
        <div className="analytics-bar-track"><i style={{ width: `${Math.max(value > 0 ? 2 : 0, value / max * 100)}%` }} /></div>
        <b>{value.toLocaleString()}</b>
      </div>;
    })}
  </div>;
}

export function AdminAnalyticsPage() {
  const [filters, setFilters] = useState<AnalyticsFilters>({});
  const [data, setData] = useState<AnalyticsOverview | null>(null);
  const [drill, setDrill] = useState<AnalyticsDrilldown | null>(null);
  const [level, setLevel] = useState<"university" | "department" | "topic" | "member">("university");
  const [selectedDepartment, setSelectedDepartment] = useState("");
  const [selectedTopic, setSelectedTopic] = useState("");
  const [selectedMember, setSelectedMember] = useState("");
  const [loading, setLoading] = useState(true);
  const [drillLoading, setDrillLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [drillError, setDrillError] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const [refreshError, setRefreshError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError(null);
    fetchAnalyticsOverview(filters)
      .then((result) => { if (active) setData(result); })
      .catch((reason: unknown) => { if (active) setError(reason instanceof Error ? reason.message : "Analytics could not be loaded."); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [filters]);

  useEffect(() => {
    let active = true;
    setDrillLoading(true);
    setDrillError(null);
    fetchAnalyticsDrilldown({ ...filters, level, department_id: selectedDepartment || filters.department_id, topic_id: selectedTopic || filters.topic_id, user_id: selectedMember || filters.user_id })
      .then((result) => { if (active) setDrill(result); })
      .catch((reason: unknown) => { if (active) setDrillError(reason instanceof Error ? reason.message : "Drill-down could not be loaded."); })
      .finally(() => { if (active) setDrillLoading(false); });
    return () => { active = false; };
  }, [filters, level, selectedDepartment, selectedTopic, selectedMember]);

  const overview = data?.overview;
  const options = data?.filter_options;
  const setFilter = (key: keyof AnalyticsFilters, value: string) => setFilters((current) => ({ ...current, [key]: value || undefined }));
  const departmentRows = data?.members_by_department ?? [];
  const activityDepartmentRows = data?.activity_by_department ?? [];
  const engagementRows = data?.engagement_over_time ?? [];
  const topicRows = data?.most_popular_topics ?? [];
  const publicationRows = data?.publication_trends ?? [];
  const publicationsByYear = Object.values(publicationRows.reduce<Record<string, { year: number; paper_count: number }>>((groups, row) => {
    const year = String(row.year);
    groups[year] ??= { year: row.year, paper_count: 0 };
    groups[year].paper_count += row.paper_count;
    return groups;
  }, {})).sort((a, b) => a.year - b.year);
  const runRefresh = async () => {
    setRefreshing(true);
    setRefreshError(null);
    try {
      await refreshAnalytics();
      const [overviewResult, drillResult] = await Promise.all([
        fetchAnalyticsOverview(filters),
        fetchAnalyticsDrilldown({ ...filters, level, department_id: selectedDepartment || filters.department_id, topic_id: selectedTopic || filters.topic_id, user_id: selectedMember || filters.user_id }),
      ]);
      setData(overviewResult);
      setDrill(drillResult);
    } catch (reason) {
      setRefreshError(reason instanceof Error ? reason.message : "Analytics refresh failed.");
    } finally {
      setRefreshing(false);
    }
  };

  return (
    <PageLayout section="Administration" title="Analytics" description="Explore institutional research, library growth, collaboration and community engagement using the DuckDB warehouse." path="/admin/analytics">
      <div className="analytics-toolbar">
        <label>From <input type="date" value={filters.start_date ?? ""} onChange={(event) => setFilter("start_date", event.target.value)} /></label>
        <label>To <input type="date" value={filters.end_date ?? ""} onChange={(event) => setFilter("end_date", event.target.value)} /></label>
        <label>Department <select value={filters.department_id ?? ""} onChange={(event) => setFilter("department_id", event.target.value)}><option value="">All departments</option>{(options?.departments ?? []).map((item) => <option key={item.department_id} value={item.department_id}>{item.department_name}</option>)}</select></label>
        <label>Topic <select value={filters.topic_id ?? ""} onChange={(event) => setFilter("topic_id", event.target.value)}><option value="">All topics</option>{(options?.topics ?? []).map((item) => <option key={item.topic_id} value={item.topic_id}>{item.topic_name}</option>)}</select></label>
        <label>Member <select value={filters.user_id ?? ""} onChange={(event) => setFilter("user_id", event.target.value)}><option value="">All members</option>{(options?.members ?? []).map((item) => <option key={item.user_id} value={item.user_id}>{item.full_name}</option>)}</select></label>
        <label>Source <select value={filters.source ?? ""} onChange={(event) => setFilter("source", event.target.value)}><option value="">All sources</option>{(options?.sources ?? []).map((item) => <option key={item.source} value={item.source}>{item.source}</option>)}</select></label>
        <Button variant="secondary" onClick={() => void runRefresh()} disabled={refreshing}><RotateCcw size={15} /> {refreshing ? "RefreshingÖ" : "Refresh warehouse"}</Button>
        <Button variant="secondary" onClick={() => setFilters({})}><RotateCcw size={15} /> Reset filters</Button>
      </div>
      {refreshError && <p className="analytics-error" role="alert">{refreshError}</p>}
      {loading ? <LoadingState label="Loading institutional analyticsÖ" /> : error ? <ErrorState title="Analytics could not be loaded" onRetry={() => setFilters((current) => ({ ...current }))}>{error}</ErrorState> : data ? <>
        <p className="analytics-meta">Source: {data.engine} ∑ Generated {new Date(data.generated_at).toLocaleString()}</p>
        <div className="analytics-kpis">
          {[["Members", overview?.total_members], ["Research papers", overview?.total_papers], ["Real papers", overview?.real_papers], ["Library saves", overview?.total_saved_papers], ["Posts", overview?.total_posts], ["Comments", overview?.total_comments], ["Searches", overview?.total_searches], ["Views", overview?.total_views]].map(([label, value]) => <Card className="analytics-kpi" key={String(label)}><span>{label}</span><AnalyticsNumber value={typeof value === "number" ? value : null} /></Card>)}
        </div>
        <div className="analytics-grid">
          <Card className="analytics-panel"><h2>Engagement over time</h2><p className="analytics-series-label">Searches</p><AnalyticsBars rows={engagementRows as unknown as Array<Record<string, unknown>>} labelKey="month" valueKey="searches" /><p className="analytics-series-label">Views</p><AnalyticsBars rows={engagementRows as unknown as Array<Record<string, unknown>>} labelKey="month" valueKey="views" /><p className="analytics-series-label">Saves</p><AnalyticsBars rows={engagementRows as unknown as Array<Record<string, unknown>>} labelKey="month" valueKey="saves" /></Card>
          <Card className="analytics-panel"><h2>Members by department</h2><AnalyticsBars rows={departmentRows as unknown as Array<Record<string, unknown>>} labelKey="department_name" valueKey="member_count" /></Card>
          <Card className="analytics-panel"><h2>Activity by department</h2><AnalyticsBars rows={activityDepartmentRows} labelKey="department_name" valueKey="total_activity" /></Card>
          <Card className="analytics-panel"><h2>Most popular topics</h2><AnalyticsBars rows={topicRows as unknown as Array<Record<string, unknown>>} labelKey="topic_name" valueKey="engagement_count" /></Card>
          <Card className="analytics-panel"><h2>Publication trends</h2><AnalyticsBars rows={publicationsByYear.slice(-12) as unknown as Array<Record<string, unknown>>} labelKey="year" valueKey="paper_count" /></Card>
        </div>
        <Card className="analytics-panel"><h2>Cross-department collaboration</h2><p className="analytics-muted">Graph snapshot; date and publication source filters do not apply to these stored edges.</p>
          {(data.cross_department_collaboration ?? []).length ? <div className="analytics-table-wrap"><table className="analytics-table"><thead><tr><th>From</th><th>To</th><th>Connections</th><th>Weight</th></tr></thead><tbody>{data.cross_department_collaboration.map((row, index) => <tr key={`${row.source_department}-${row.target_department}-${index}`}><td>{row.source_department}</td><td>{row.target_department}</td><td>{row.edge_count}</td><td>{row.total_weight}</td></tr>)}</tbody></table></div> : <p className="analytics-muted">No cross-department collaboration records for these filters.</p>}
        </Card>
        <div className="analytics-grid">
          <Card className="analytics-panel"><h2>Most saved papers</h2>{(data.most_saved_papers ?? []).map((row) => <div className="analytics-list-row" key={row.item_id}><span>{row.title}</span><b>{row.filtered_save_count}</b></div>)}</Card>
          <Card className="analytics-panel"><h2>Most discussed papers</h2>{(data.most_discussed_papers ?? []).map((row) => <div className="analytics-list-row" key={row.item_id}><span>{row.title}</span><b>{row.post_count} posts</b></div>)}</Card>
        </div>
        <Card className="analytics-panel">
          <div className="analytics-drill-head"><h2>Institutional drill-down</h2><div className="analytics-levels">{(["university", "department", "topic", "member"] as const).map((item) => <Button key={item} variant="secondary" onClick={() => setLevel(item)}>{item[0].toUpperCase() + item.slice(1)}</Button>)}</div></div>
          <div className="analytics-toolbar analytics-toolbar--drill">
            <label>Department <select value={selectedDepartment || filters.department_id || ""} onChange={(event) => setSelectedDepartment(event.target.value)}><option value="">Select department</option>{(options?.departments ?? []).map((item) => <option key={item.department_id} value={item.department_id}>{item.department_name}</option>)}</select></label>
            <label>Topic <select value={selectedTopic || filters.topic_id || ""} onChange={(event) => setSelectedTopic(event.target.value)}><option value="">Select topic</option>{(options?.topics ?? []).map((item) => <option key={item.topic_id} value={item.topic_id}>{item.topic_name}</option>)}</select></label>
            <label>Member <select value={selectedMember || filters.user_id || ""} onChange={(event) => setSelectedMember(event.target.value)}><option value="">Select member</option>{(options?.members ?? []).map((item) => <option key={item.user_id} value={item.user_id}>{item.full_name}</option>)}</select></label>
          </div>
          {drillLoading ? <LoadingState label="Loading drill-downÖ" /> : drillError ? <p className="analytics-error">{drillError}</p> : drill ? <AnalyticsDrillView data={drill} /> : <p className="analytics-muted">Choose a drill-down level.</p>}
        </Card>
      </> : <EmptyState title="No analytics data">The warehouse returned an empty analytics response.</EmptyState>}
    </PageLayout>
  );
}

function AnalyticsDrillView({ data }: { data: AnalyticsDrilldown }) {
  if (data.level === "university" || data.level === "department") {
    const rows = data.items ?? [];
    return rows.length ? <div className="analytics-table-wrap"><table className="analytics-table"><thead><tr><th>{data.level === "university" ? "Department" : "Topic"}</th><th>Members</th><th>Saves</th><th>Posts</th><th>Events</th></tr></thead><tbody>{rows.map((row, index) => <tr key={String(row.department_id ?? row.topic_id ?? index)}><td>{String(row.department_name ?? row.topic_name ?? "ó")}</td><td>{row.members ?? row.interested_members ?? "ó"}</td><td>{row.saves ?? "ó"}</td><td>{row.posts ?? "ó"}</td><td>{row.events ?? row.engagement_score ?? "ó"}</td></tr>)}</tbody></table></div> : <p className="analytics-muted">No records at this level. Select a department when viewing topic-level details.</p>;
  }
  if (data.level === "topic") return <div className="analytics-drill-detail"><h3>{data.topic?.topic_name ?? "Select a topic"}</h3><p>{(data.members ?? []).length} related members ∑ {(data.papers ?? []).length} related papers</p>{(data.members ?? []).map((item) => <div className="analytics-list-row" key={item.user_id}><span>{item.full_name} ∑ {item.role} ∑ {item.department_name ?? "No department"}</span><b>{item.topic_saves} saves / {item.topic_posts} posts</b></div>)}</div>;
  return <div className="analytics-drill-detail"><h3>{data.member?.full_name ?? "Select a member"}</h3>{data.member ? <p>{data.member.department_name ?? "No department"} ∑ {data.member.role} ∑ {data.member.total_saves} saves ∑ {data.member.total_posts} posts ∑ {data.member.total_comments} comments</p> : <p className="analytics-muted">Select a member above to inspect activity.</p>}</div>;
}

export function NotFoundPage() {
  return (
    <div className="page-stack">
      <Breadcrumbs items={[rootCrumb, { label: "Not found" }]} />
      <PageHeader eyebrow="404 ¬∑ Not found" title="This page is not in the commons" description="The address may have changed, or this route has not been added yet." />
      <Card className="not-found-card">
        <div className="not-found-card__mark">404</div>
        <EmptyState title="No page at this address">Use the navigation to return to a workspace.</EmptyState>
        <Link className="button button--primary" to="/">Return home <ArrowUpRight size={16} aria-hidden="true" /></Link>
      </Card>
    </div>
  );
}

export { ErrorState, LoadingState };
