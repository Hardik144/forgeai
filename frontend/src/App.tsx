import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { AppShell } from './components/layout/AppShell';
import { ThemeProvider } from './components/ui/ThemeProvider';
import { ToastProvider } from './components/ui/Toast';
import { AgentConfigPage } from './pages/AgentConfigPage';
import { EvaluationPage } from './pages/EvaluationPage';
import { KnowledgeBasePage } from './pages/KnowledgeBasePage';
import { OptimizationPage } from './pages/OptimizationPage';
import { PlaygroundPage } from './pages/PlaygroundPage';
import { ProjectOverviewPage } from './pages/ProjectOverviewPage';
import { ProjectsPage } from './pages/ProjectsPage';
import { ReportsPage } from './pages/ReportsPage';
import { RequirementsPage } from './pages/RequirementsPage';

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      refetchOnWindowFocus: false,
    },
  },
});

export function AppRoutes() {
  return (
    <Routes>
      <Route
        path="/"
        element={
          <AppShell>
            <ProjectsPage />
          </AppShell>
        }
      />
      <Route
        path="/projects/:projectId"
        element={
          <AppShell>
            <ProjectOverviewPage />
          </AppShell>
        }
      />
      <Route
        path="/projects/:projectId/knowledge-base"
        element={
          <AppShell>
            <KnowledgeBasePage />
          </AppShell>
        }
      />
      <Route
        path="/projects/:projectId/requirements"
        element={
          <AppShell>
            <RequirementsPage />
          </AppShell>
        }
      />
      <Route
        path="/projects/:projectId/agent"
        element={
          <AppShell>
            <AgentConfigPage />
          </AppShell>
        }
      />
      <Route
        path="/projects/:projectId/evaluations"
        element={
          <AppShell>
            <EvaluationPage />
          </AppShell>
        }
      />
      <Route
        path="/projects/:projectId/optimization"
        element={
          <AppShell>
            <OptimizationPage />
          </AppShell>
        }
      />
      <Route
        path="/projects/:projectId/playground"
        element={
          <AppShell>
            <PlaygroundPage />
          </AppShell>
        }
      />
      <Route
        path="/projects/:projectId/reports"
        element={
          <AppShell>
            <ReportsPage />
          </AppShell>
        }
      />
      <Route
        path="/playground"
        element={
          <AppShell>
            <PlaygroundPage />
          </AppShell>
        }
      />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <ThemeProvider>
        <ToastProvider>
          <BrowserRouter>
            <AppRoutes />
          </BrowserRouter>
        </ToastProvider>
      </ThemeProvider>
    </QueryClientProvider>
  );
}
