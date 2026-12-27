import { type ComponentType, lazy, Suspense } from 'react'
import { createBrowserRouter, Navigate } from 'react-router'
import { RouteErrorFallback, RouteSuspenseFallback } from '@/components/feedback/ErrorBoundary'
import { AppShell } from '@/components/layout/AppShell'

const MarketPage = lazy(() => import('@/features/market/MarketPage').then((mod) => ({ default: mod.MarketPage })))
const CharacterDetailPage = lazy(() =>
  import('@/features/character-detail/CharacterDetailPage').then((mod) => ({
    default: mod.CharacterDetailPage,
  })),
)
const StudioPage = lazy(() => import('@/features/studio/StudioPage').then((mod) => ({ default: mod.StudioPage })))
const HistoryPage = lazy(() => import('@/features/history/HistoryPage').then((mod) => ({ default: mod.HistoryPage })))
const ProfilePage = lazy(() => import('@/features/profile/ProfilePage').then((mod) => ({ default: mod.ProfilePage })))
const ChatWorkbenchPage = lazy(() =>
  import('@/features/chat-workbench/ChatWorkbenchPage').then((mod) => ({
    default: mod.ChatWorkbenchPage,
  })),
)
const LeaderboardsPage = lazy(() =>
  import('@/features/leaderboards/LeaderboardsPage').then((mod) => ({ default: mod.LeaderboardsPage })),
)
const TagsDirectoryPage = lazy(() =>
  import('@/features/tags/TagsDirectoryPage').then((mod) => ({ default: mod.TagsDirectoryPage })),
)
const CreatorProfilePage = lazy(() =>
  import('@/features/creators/CreatorProfilePage').then((mod) => ({ default: mod.CreatorProfilePage })),
)
const PlazaPage = lazy(() => import('@/features/plaza/PlazaPage').then((mod) => ({ default: mod.PlazaPage })))

function withSuspense(Page: ComponentType) {
  return (
    <Suspense fallback={<RouteSuspenseFallback />}>
      <Page />
    </Suspense>
  )
}

/** C 端主应用 React Router 7 路由表（零假页面，按业务特性懒加载拆分产物）。 */
export const router = createBrowserRouter([
  {
    path: '/',
    element: <AppShell />,
    errorElement: <RouteErrorFallback />,
    children: [
      { index: true, element: withSuspense(MarketPage) },
      { path: 'characters/:characterId', element: withSuspense(CharacterDetailPage) },
      { path: 'leaderboards', element: withSuspense(LeaderboardsPage) },
      { path: 'tags', element: withSuspense(TagsDirectoryPage) },
      { path: 'creators/:creatorId', element: withSuspense(CreatorProfilePage) },
      { path: 'plaza', element: withSuspense(PlazaPage) },
      { path: 'studio', element: withSuspense(StudioPage) },
      { path: 'studio/:characterId', element: withSuspense(StudioPage) },
      { path: 'history', element: withSuspense(HistoryPage) },
      { path: 'character-cards', element: withSuspense(HistoryPage) },
      { path: 'profile', element: withSuspense(ProfilePage) },
      { path: 'chat', element: withSuspense(ChatWorkbenchPage) },
      { path: 'chat/:sessionId', element: withSuspense(ChatWorkbenchPage) },
      { path: '*', element: <Navigate to="/" replace /> },
    ],
  },
])
