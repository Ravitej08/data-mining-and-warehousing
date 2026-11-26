import { useState } from "react";
import {
  Activity,
  ArrowUpRight,
  BookOpen,
  ChartNoAxesCombined,
  Database,
  FileSearch,
  Library,
  MessageSquareText,
  Search,
  ShieldCheck,
  Sparkles,
  UsersRound,
} from "lucide-react";
import { Link } from "react-router-dom";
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
  { label: "People", value: "people" },
  { label: "Discussions", value: "discussions" },
  { label: "Topics", value: "topics" },
];

export function SearchPage() {
  const [activeTab, setActiveTab] = useState("papers");
  return (
    <PageLayout
      section="Discovery"
      title="Search the commons"
      description="A unified starting point for research, people, conversations, and topics."
      path="/search"
    >
      <FoundationNote>Search controls and result categories are a layout preview; no query is submitted and no results are fabricated.</FoundationNote>
      <Card className="search-workspace">
        <div className="search-workspace__form">
          <Input inputId="research-query" label="Research query" placeholder="Search by title, topic, or question" disabled />
          <Button disabled><Search size={16} aria-hidden="true" /> Search</Button>
        </div>
        <div className="search-workspace__meta">
          <span>Search modes</span>
          <div className="mode-chips" aria-label="Search modes available in the existing API">
            <Badge tone="navy">Keyword</Badge><Badge tone="navy">Semantic</Badge><Badge tone="teal">Hybrid</Badge>
          </div>
        </div>
        <Tabs items={searchTabs} value={activeTab} onChange={setActiveTab} label="Search result categories" />
        <EmptyState title={`${searchTabs.find((tab) => tab.value === activeTab)?.label} results will appear here`}>
          This design foundation is not connected to search data. No results are being shown.
        </EmptyState>
      </Card>
    </PageLayout>
  );
}

export function CommunityPage() {
  return (
    <PageLayout section="Community" title="Research conversations" description="A thoughtful space for sharing ideas, questions, and research in progress." path="/community">
      <FoundationNote />
      <div className="toolbar-row">
        <div className="filter-placeholder"><span>All discussions</span><span>By topic</span><span>By department</span></div>
        <Button disabled>Start a discussion</Button>
      </div>
      <Card><EmptyState title="Conversations will live here">Posts, topic filters, and discussion threads are not connected in this design phase.</EmptyState></Card>
    </PageLayout>
  );
}

export function DiscussionDetailPage() {
  return (
    <PageLayout section="Community" title="Discussion" description="A focused thread for research questions and scholarly exchange." path="/community">
      <Card><EmptyState title="Discussion details are not connected">A discussion will appear here when post and thread APIs are available.</EmptyState></Card>
    </PageLayout>
  );
}

export function LibraryPage() {
  const [activeTab, setActiveTab] = useState("catalogue");
  const tabs = [
    { label: "Catalogue", value: "catalogue" },
    { label: "Saved research", value: "saved" },
    { label: "Collections", value: "collections" },
  ];
  return (
    <PageLayout section="Library" title="Research library" description="Discover scholarly work and shape a personal collection of useful research." path="/library">
      <FoundationNote />
      <Card>
        <Tabs items={tabs} value={activeTab} onChange={setActiveTab} label="Library sections" />
        <div className="library-toolbar">
          <Input inputId="library-filter" label="Filter research" placeholder="Title, author, or topic" disabled />
          <Button variant="secondary" disabled>Refine</Button>
        </div>
        <EmptyState title={`${tabs.find((tab) => tab.value === activeTab)?.label} will appear here`}>
          The library layout is ready; there are no live catalogue, saved-item, or collection results connected.
        </EmptyState>
      </Card>
    </PageLayout>
  );
}

export function ResearchItemPage() {
  return (
    <PageLayout section="Library" title="Research item" description="A detailed view for publication metadata, authorship, citations, and source provenance." path="/library">
      <FoundationNote />
      <Card className="detail-placeholder">
        <div className="detail-placeholder__icon"><FileSearch size={24} aria-hidden="true" /></div>
        <EmptyState title="Publication details are not connected">Select a research item from a live library once the detail API is available.</EmptyState>
      </Card>
    </PageLayout>
  );
}

export function CollectionsPage() {
  return (
    <PageLayout section="Library" title="Collections" description="Organize saved research into collections for projects, courses, and questions." path="/library">
      <FoundationNote />
      <div className="collection-intro">
        <Card className="collection-intro__card">
          <div className="detail-placeholder__icon"><Library size={22} aria-hidden="true" /></div>
          <h2>Curate research with purpose</h2>
          <p>Collections provide a home for papers gathered around a shared inquiry.</p>
          <Button disabled>Create a collection</Button>
        </Card>
        <Card><EmptyState title="Your collections will appear here">Collection data and actions are not connected yet.</EmptyState></Card>
      </div>
    </PageLayout>
  );
}

export function CollectionDetailPage() {
  return (
    <PageLayout section="Library" title="Collection" description="A focused view of saved research and notes within a collection." path="/library">
      <Card><EmptyState title="Collection contents are not connected">Saved papers and collection details will appear when library APIs are available.</EmptyState></Card>
    </PageLayout>
  );
}

export function PeoplePage() {
  return (
    <PageLayout section="People" title="Research community" description="Find colleagues by department, expertise, and shared research interests." path="/people">
      <FoundationNote />
      <Card>
        <div className="directory-toolbar">
          <Input inputId="people-filter" label="Find a researcher" placeholder="Name, department, or research interest" disabled />
          <Button variant="secondary" disabled>Filters</Button>
        </div>
        <EmptyState title="Researcher profiles will appear here">Directory results are not connected. No member accounts are shown in this preview.</EmptyState>
      </Card>
    </PageLayout>
  );
}

export function PersonDetailPage() {
  return (
    <PageLayout section="People" title="Researcher profile" description="A scholarly profile for interests, publications, and collaborations." path="/people">
      <Card><EmptyState title="Profile details are not connected">No user or researcher data is displayed in this design placeholder.</EmptyState></Card>
    </PageLayout>
  );
}

export function RecommendationsPage() {
  return (
    <PageLayout section="For you" title="Recommendations" description="Research and connections selected to help move your inquiry forward." path="/recommendations">
      <FoundationNote>Recommendation cards will include a clear explanation of why each item is relevant once recommendation services exist.</FoundationNote>
      <div className="recommendation-grid">
        <Card><div className="card-heading"><Sparkles size={18} /><h2>Research to explore</h2></div><EmptyState title="No recommendations loaded">Paper recommendations and their explanations are not connected.</EmptyState></Card>
        <Card><div className="card-heading"><UsersRound size={18} /><h2>People to discover</h2></div><EmptyState title="No researcher suggestions loaded">People recommendations are not connected.</EmptyState></Card>
      </div>
    </PageLayout>
  );
}

export function TrendsPage() {
  return (
    <PageLayout section="Explore" title="Research trends" description="Follow emerging topics and see how scholarly conversations develop over time." path="/trends">
      <FoundationNote />
      <Card className="trend-panel">
        <div className="section-heading">
          <div><p className="eyebrow">Topic activity</p><h2>Explore changes over time</h2></div>
          <Badge>Awaiting trend data</Badge>
        </div>
        <div className="chart-placeholder" role="img" aria-label="Empty chart area; trend data is not connected">
          <span>No trend data connected</span>
          <div className="chart-placeholder__grid" aria-hidden="true"><i /><i /><i /><i /></div>
        </div>
        <p className="muted-copy">This chart area is intentionally empty until verified trend data is available.</p>
      </Card>
    </PageLayout>
  );
}

export function AssistantPage() {
  return (
    <PageLayout section="Research tools" title="Research Assistant" description="Explore a question with answers grounded in research and transparent citations." path="/assistant">
      <FoundationNote>Assistant responses and citations are not generated in this design foundation.</FoundationNote>
      <Card className="assistant-workspace">
        <div className="assistant-welcome">
          <div className="assistant-welcome__icon"><Sparkles size={20} aria-hidden="true" /></div>
          <p className="eyebrow">A grounded research companion</p>
          <h2>Begin with a question.</h2>
          <p>When connected, this space will help explore research and make supporting sources easy to inspect.</p>
        </div>
        <label className="field__label" htmlFor="assistant-question">Your research question</label>
        <textarea id="assistant-question" className="input assistant-input" placeholder="Ask a question about a research topic…" disabled />
        <div className="assistant-workspace__footer"><span>Responses will include citations to source materials.</span><Button disabled>Ask the assistant</Button></div>
      </Card>
    </PageLayout>
  );
}

export function ProfilePage() {
  return (
    <PageLayout section="Workspace" title="Your profile" description="A profile for sharing research interests, affiliation, and scholarly work." path="/profile">
      <FoundationNote>Authentication and profile editing are not implemented. This page does not represent a signed-in user.</FoundationNote>
      <div className="profile-layout">
        <Card className="profile-card">
          <div className="profile-card__avatar"><UsersRound size={25} aria-hidden="true" /></div>
          <h2>Profile preview</h2>
          <p className="muted-copy">No account is signed in.</p>
          <Button variant="secondary" disabled>Edit profile</Button>
        </Card>
        <Card><EmptyState title="Research interests will appear here">Profile, affiliation, and publication details are not connected.</EmptyState></Card>
      </div>
    </PageLayout>
  );
}

const sourceNames = [
  { name: "OpenAlex", detail: "Scholarly works and metadata" },
  { name: "arXiv", detail: "Preprints and subject categories" },
];

export function AdminIngestionPage() {
  return (
    <PageLayout section="Administration" title="Research ingestion" description="Review external research sources and ingestion activity." path="/admin/ingestion">
      <FoundationNote>Operations are not available here. Source credentials, run status, and controls are not displayed.</FoundationNote>
      <section className="section-block">
        <div className="section-heading"><div><p className="eyebrow">Source connectors</p><h2>External research sources</h2></div><Badge tone="amber">No live status</Badge></div>
        <div className="source-grid">
          {sourceNames.map((source) => (
            <Card className="source-card" key={source.name}>
              <div className="source-card__mark"><Database size={19} aria-hidden="true" /></div>
              <div><h3>{source.name}</h3><p>{source.detail}</p></div>
              <Badge>Connector view</Badge>
            </Card>
          ))}
        </div>
      </section>
      <Card><div className="card-heading"><Activity size={18} /><h2>Recent runs</h2></div><EmptyState title="No run history loaded">Ingestion controls and run details require an authorized API.</EmptyState></Card>
    </PageLayout>
  );
}

export function AdminMonitoringPage() {
  return (
    <PageLayout section="Administration" title="Monitoring" description="A central view for research activity signals, topic spikes, and operational alerts." path="/admin/monitoring">
      <FoundationNote>Monitoring data is not fetched or inferred in this placeholder.</FoundationNote>
      <div className="monitoring-layout">
        <Card><div className="card-heading"><Activity size={18} /><h2>Activity signals</h2></div><EmptyState title="No signals loaded">Verified activity and topic-spike data will appear here.</EmptyState></Card>
        <Card><div className="card-heading"><ShieldCheck size={18} /><h2>Review queue</h2></div><EmptyState title="No alerts loaded">Alerts and review actions are not connected.</EmptyState></Card>
      </div>
    </PageLayout>
  );
}

export function AdminAnalyticsPage() {
  return (
    <PageLayout section="Administration" title="Analytics" description="Explore platform-wide research and community activity with traceable drill-downs." path="/admin/analytics">
      <FoundationNote>Metric values are intentionally omitted until analytics data is available.</FoundationNote>
      <div className="metric-placeholder-grid">
        {["Research activity", "Library growth", "Community discussion"].map((label) => (
          <Card className="metric-placeholder" key={label}>
            <span className="eyebrow">{label}</span>
            <strong aria-label="No metric value available">—</strong>
            <span>Metric not connected</span>
          </Card>
        ))}
      </div>
      <Card className="analytics-chart">
        <div className="card-heading"><ChartNoAxesCombined size={18} /><h2>Explore platform activity</h2></div>
        <EmptyState title="Analytics are not connected">Charts and drill-down records will be shown when authorized analytics endpoints are available.</EmptyState>
      </Card>
    </PageLayout>
  );
}

export function NotFoundPage() {
  return (
    <div className="page-stack">
      <Breadcrumbs items={[rootCrumb, { label: "Not found" }]} />
      <PageHeader eyebrow="404 · Not found" title="This page is not in the commons" description="The address may have changed, or this route has not been added yet." />
      <Card className="not-found-card">
        <div className="not-found-card__mark">404</div>
        <EmptyState title="No page at this address">Use the navigation to return to a workspace.</EmptyState>
        <Link className="button button--primary" to="/">Return home <ArrowUpRight size={16} aria-hidden="true" /></Link>
      </Card>
    </div>
  );
}

export { ErrorState, LoadingState };
