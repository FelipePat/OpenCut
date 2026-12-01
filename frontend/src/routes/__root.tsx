import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { createRootRouteWithContext, HeadContent, Link, Outlet } from '@tanstack/react-router';
import { Toaster } from 'sonner';
import { WorkspaceProvider } from '@/features/workspace/store';
import { WorkspaceShell } from '@/features/workspace/shell';
import { Button } from '@/components/ui/button';
export const Route = createRootRouteWithContext<{ queryClient: QueryClient }>()({
  component: Root,
  notFoundComponent: NotFound,
});
function Root() {
  const { queryClient } = Route.useRouteContext();
  return <QueryClientProvider client={queryClient}><HeadContent /><WorkspaceProvider><WorkspaceShell><Outlet /></WorkspaceShell><Toaster theme="dark" position="bottom-right" /></WorkspaceProvider></QueryClientProvider>;
}
function NotFound() {
  return <div className="empty-state"><h1 className="text-xl text-foreground">Page not found</h1><Button asChild className="mt-5"><Link to="/">Dashboard</Link></Button></div>;
}
