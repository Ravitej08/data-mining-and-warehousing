import { BrowserRouter, Route, Routes } from "react-router-dom";
import { AppShell } from "./components/AppShell";
import {
  AdminAnalyticsPage,
  AdminIngestionPage,
  AdminMonitoringPage,
  AssistantPage,
  CollectionDetailPage,
  CollectionsPage,
  CommunityPage,
  DiscussionDetailPage,
  HomePage,
  LibraryPage,
  NotFoundPage,
  PeoplePage,
  PersonDetailPage,
  ProfilePage,
  RecommendationsPage,
  ResearchItemPage,
  SearchPage,
  TrendsPage,
} from "./pages/Pages";

export function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<AppShell />}>
          <Route index element={<HomePage />} />
          <Route path="search" element={<SearchPage />} />
          <Route path="community" element={<CommunityPage />} />
          <Route path="community/posts/:postId" element={<DiscussionDetailPage />} />
          <Route path="library" element={<LibraryPage />} />
          <Route path="library/items/:itemId" element={<ResearchItemPage />} />
          <Route path="library/collections" element={<CollectionsPage />} />
          <Route path="library/collections/:collectionId" element={<CollectionDetailPage />} />
          <Route path="people" element={<PeoplePage />} />
          <Route path="people/:personId" element={<PersonDetailPage />} />
          <Route path="recommendations" element={<RecommendationsPage />} />
          <Route path="trends" element={<TrendsPage />} />
          <Route path="assistant" element={<AssistantPage />} />
          <Route path="profile" element={<ProfilePage />} />
          <Route path="admin/ingestion" element={<AdminIngestionPage />} />
          <Route path="admin/monitoring" element={<AdminMonitoringPage />} />
          <Route path="admin/analytics" element={<AdminAnalyticsPage />} />
          <Route path="*" element={<NotFoundPage />} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
}
