import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  ApiError,
  factoryApiClient,
  getApiBaseUrl,
} from './services/apiClient';
import {
  subscribeWorkflowEvents,
  TERMINAL_SSE_EVENTS,
  type SseConnectionState,
} from './services/sseClient';
import {
  mapDebugArtifactsToReports,
  mapDocumentationArtifact,
  mapEventsToLogs,
  mapTestReports,
  mapWorkflowToStages,
} from './services/workflowMapper';
import type {
  ApprovalRecordDTO,
  ArtifactSummaryDTO,
  DebugCycleReport,
  DebuggingArtifactContentDTO,
  DocumentationArtifactContentDTO,
  EventDTO,
  HealthResponseDTO,
  PageId,
  ProjectCreationInput,
  ProjectDTO,
  ProjectDocumentation,
  ProjectStatsDTO,
  TaskDTO,
  WorkflowDTO,
  WorkflowDetailDTO,
  WorkspaceSettings,
} from './types/factory';
import { Sidebar } from './components/layout/Sidebar';
import { TopBar } from './components/layout/TopBar';
import { CreateProjectPage } from './pages/CreateProjectPage';
import { DashboardPage } from './pages/DashboardPage';
import { WorkflowMonitorPage } from './pages/WorkflowMonitorPage';
import { FilesExplorerPage } from './pages/FilesExplorerPage';
import { TestingResultsPage } from './pages/TestingResultsPage';
import { DebuggingResultsPage } from './pages/DebuggingResultsPage';
import { DocumentationPage } from './pages/DocumentationPage';
import { SettingsPage } from './pages/SettingsPage';

const PAGE_TITLES: Record<PageId, string> = {
  create: 'New Project',
  dashboard: 'Dashboard',
  workflow: 'Workflow Pipeline',
  files: 'Generated Files Explorer',
  testing: 'Testing Results',
  debugging: 'Debugging & Self-Healing',
  documentation: 'Documentation Viewer',
  settings: 'Settings',
};

const TERMINAL_WORKFLOW_STATES = new Set<string>(['COMPLETED', 'FAILED', 'CANCELLED']);

export const App: React.FC = () => {
  const [settings, setSettings] = useState<WorkspaceSettings>(() => ({
    theme: 'dark',
    defaultLanguage: 'python',
    defaultFramework: 'fastapi',
    defaultDatabase: 'sqlite',
    defaultMaxRetries: 3,
    primaryModel: 'gemini-2.5-flash',
    fallbackModel: 'gemini-2.0-flash',
    temperature: 0.2,
    maxOutputTokens: 8192,
    apiBaseUrlPlaceholder: getApiBaseUrl(),
    apiKeyConfiguredPlaceholder: false,
  }));

  const [activePage, setActivePage] = useState<PageId>('dashboard');
  const [mobileOpen, setMobileOpen] = useState(false);

  // Backend health & listing state
  const [backendHealth, setBackendHealth] = useState<HealthResponseDTO | null>(null);
  const [backendConnected, setBackendConnected] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [isLoadingWorkspace, setIsLoadingWorkspace] = useState(false);

  const [projects, setProjects] = useState<ProjectDTO[]>([]);
  const [stats, setStats] = useState<ProjectStatsDTO | null>(null);
  const [workflows, setWorkflows] = useState<WorkflowDTO[]>([]);
  const [activeProjectId, setActiveProjectId] = useState<string | null>(null);
  const [activeWorkflowId, setActiveWorkflowId] = useState<string | null>(null);

  // Active workflow detail state
  const [workflowDetail, setWorkflowDetail] = useState<WorkflowDetailDTO | null>(null);
  const [tasks, setTasks] = useState<TaskDTO[]>([]);
  const [events, setEvents] = useState<EventDTO[]>([]);
  const [approvals, setApprovals] = useState<ApprovalRecordDTO[]>([]);
  const [isSubmittingApproval, setIsSubmittingApproval] = useState(false);
  const [approvalError, setApprovalError] = useState<string | null>(null);
  const [artifacts, setArtifacts] = useState<ArtifactSummaryDTO[]>([]);
  const [workspaceFiles, setWorkspaceFiles] = useState<string[]>([]);
  const [fileContents, setFileContents] = useState<Record<string, string>>({});
  const [isLoadingFile, setIsLoadingFile] = useState(false);
  const [fileError, setFileError] = useState<string | null>(null);
  const [debugReports, setDebugReports] = useState<DebugCycleReport[]>([]);
  const [documentation, setDocumentation] = useState<ProjectDocumentation | null>(null);

  // Submission, cancellation & SSE state
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [isCancelling, setIsCancelling] = useState(false);
  const [sseState, setSseState] = useState<SseConnectionState>('idle');
  const [sseError, setSseError] = useState<string | null>(null);

  const sseHandleRef = useRef<{ close: () => void } | null>(null);

  useEffect(() => {
    const root = document.documentElement;
    if (settings.theme === 'light') {
      root.classList.remove('dark');
      root.classList.add('light');
    } else {
      root.classList.remove('light');
      root.classList.add('dark');
    }
  }, [settings.theme]);

  const checkHealthAndOverview = useCallback(async () => {
    setIsLoadingWorkspace(true);
    try {
      const [health, projList, projStats, wfList] = await Promise.all([
        factoryApiClient.checkHealth(),
        factoryApiClient.listProjects(0, 50),
        factoryApiClient.getProjectStats(),
        factoryApiClient.listWorkflows(0, 50),
      ]);
      setBackendHealth(health);
      setBackendConnected(health.status === 'ok');
      setLoadError(null);
      setProjects(projList.items);
      setStats(projStats);
      setWorkflows(wfList);

      if (!activeProjectId && projList.items.length > 0) {
        const newestProject = projList.items[0];
        setActiveProjectId(newestProject.id);
        const matchingWf = wfList.find((w) => w.project_id === newestProject.id);
        setActiveWorkflowId(matchingWf ? matchingWf.id : null);
      } else if (activeProjectId && !activeWorkflowId) {
        const matchingWf = wfList.find((w) => w.project_id === activeProjectId);
        if (matchingWf) setActiveWorkflowId(matchingWf.id);
      }
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : 'Unable to connect to FastAPI backend.';
      setBackendConnected(false);
      setBackendHealth(null);
      setLoadError(msg);
    } finally {
      setIsLoadingWorkspace(false);
    }
  }, [activeProjectId, activeWorkflowId]);

  const loadDebuggingAndDocumentation = useCallback(
    async (projectId: string, wfDetail: WorkflowDetailDTO, publicFiles: string[]) => {
      // Load Debugging artifacts + backup snapshots if any debug cycles ran
      if (wfDetail.retry_count > 0 || wfDetail.recent_stages.includes('DEBUGGING')) {
        try {
          const internalList = await factoryApiClient.listProjectFiles(projectId, true);
          const debugJsonPaths = internalList.files
            .filter((p) => p.startsWith('.patchpilot/debug_report_cycle_') && p.endsWith('.json'))
            .sort();
          const backupPaths = internalList.files.filter((p) =>
            p.startsWith('.patchpilot/backups/')
          );

          const parsedDebugs: DebuggingArtifactContentDTO[] = [];
          const contentCache: Record<string, string> = {};

          for (const dbgPath of debugJsonPaths) {
            try {
              const fileRes = await factoryApiClient.readProjectFile(projectId, dbgPath);
              parsedDebugs.push(JSON.parse(fileRes.content) as DebuggingArtifactContentDTO);
            } catch {
              // Ignore single missing file
            }
          }

          if (parsedDebugs.length === 0) {
            try {
              const art = await factoryApiClient.getStageArtifact<DebuggingArtifactContentDTO>(
                projectId,
                'DEBUGGING'
              );
              parsedDebugs.push(art.content);
            } catch {
              // No DEBUGGING artifact yet
            }
          }

          const pathsToFetch = new Set<string>(backupPaths);
          for (const rep of parsedDebugs) {
            for (const mod of rep.modified_files) {
              if (publicFiles.includes(mod)) {
                pathsToFetch.add(mod);
              }
            }
          }

          await Promise.all(
            Array.from(pathsToFetch).map(async (p) => {
              try {
                const res = await factoryApiClient.readProjectFile(projectId, p);
                contentCache[p] = res.content;
              } catch {
                // Ignore read failure
              }
            })
          );

          setDebugReports(mapDebugArtifactsToReports(parsedDebugs, contentCache, backupPaths));
        } catch {
          setDebugReports([]);
        }
      } else {
        setDebugReports([]);
      }

      // Load Documentation artifact + README.md
      if (
        wfDetail.recent_stages.includes('DOCUMENTATION') ||
        publicFiles.includes('README.md')
      ) {
        let docContent: DocumentationArtifactContentDTO | null = null;
        let rawReadme: string | null = null;

        try {
          const docArt = await factoryApiClient.getStageArtifact<DocumentationArtifactContentDTO>(
            projectId,
            'DOCUMENTATION'
          );
          docContent = docArt.content;
        } catch {
          docContent = null;
        }

        if (publicFiles.includes('README.md')) {
          try {
            const readmeRes = await factoryApiClient.readProjectFile(projectId, 'README.md');
            rawReadme = readmeRes.content;
          } catch {
            rawReadme = null;
          }
        }

        setDocumentation(mapDocumentationArtifact(docContent, rawReadme));
      } else {
        setDocumentation(null);
      }
    },
    []
  );

  const loadWorkflowSnapshot = useCallback(
    async (projectId: string, workflowId: string) => {
      try {
        const [wfDetail, wfTasks, wfEvents, wfApprovals, wfArtifacts, filesRes] = await Promise.all([
          factoryApiClient.getWorkflowDetail(workflowId),
          factoryApiClient.listProjectTasks(projectId, workflowId),
          factoryApiClient.getWorkflowEvents(workflowId, 0, 500),
          factoryApiClient.listWorkflowApprovals(workflowId).catch(() => []),
          factoryApiClient.listProjectArtifacts(projectId),
          factoryApiClient.listProjectFiles(projectId, false),
        ]);
        setWorkflowDetail(wfDetail);
        setTasks(wfTasks);
        setEvents(wfEvents);
        setApprovals(wfApprovals);
        setArtifacts(wfArtifacts);
        setWorkspaceFiles(filesRes.files);
        await loadDebuggingAndDocumentation(projectId, wfDetail, filesRes.files);
      } catch (err) {
        const msg = err instanceof ApiError ? err.message : 'Failed to load workflow state.';
        setLoadError(msg);
      }
    },
    [loadDebuggingAndDocumentation]
  );

  useEffect(() => {
    void checkHealthAndOverview();
  }, [checkHealthAndOverview]);

  // Load selected workflow details and manage SSE lifecycle
  useEffect(() => {
    if (sseHandleRef.current) {
      sseHandleRef.current.close();
      sseHandleRef.current = null;
    }

    if (!activeProjectId || !activeWorkflowId) {
      setWorkflowDetail(null);
      setTasks([]);
      setEvents([]);
      setApprovals([]);
      setArtifacts([]);
      setWorkspaceFiles([]);
      setDebugReports([]);
      setDocumentation(null);
      setSseState('idle');
      return;
    }

    let cancelled = false;

    const initWorkflowAndStream = async () => {
      await loadWorkflowSnapshot(activeProjectId, activeWorkflowId);
      if (cancelled) return;

      const latestWf = await factoryApiClient
        .getWorkflowDetail(activeWorkflowId)
        .catch(() => null);
      if (cancelled || !latestWf) return;

      if (TERMINAL_WORKFLOW_STATES.has(latestWf.current_state.toUpperCase())) {
        setSseState('closed');
        return;
      }

      setSseError(null);
      const handle = subscribeWorkflowEvents(activeWorkflowId, {
        initialAfterId: 0,
        onStateChange: (state) => {
          if (!cancelled) setSseState(state);
        },
        onError: (msg) => {
          if (!cancelled) setSseError(msg);
        },
        onEvent: (incomingEvent) => {
          if (cancelled) return;
          setEvents((prev) => {
            if (prev.some((e) => e.id === incomingEvent.id)) return prev;
            return [...prev, incomingEvent];
          });

          const sseName = incomingEvent.sse_event ?? incomingEvent.event_type;
          if (
            sseName === 'workflow.stage_changed' ||
            sseName === 'agent.started' ||
            sseName === 'agent.completed' ||
            sseName === 'agent.failed' ||
            sseName === 'testing.completed' ||
            sseName === 'debugging.completed' ||
            sseName === 'approval.requested' ||
            sseName === 'approval.resolved' ||
            sseName === 'approval.expired' ||
            TERMINAL_SSE_EVENTS.has(sseName)
          ) {
            void loadWorkflowSnapshot(activeProjectId, activeWorkflowId);
            void checkHealthAndOverview();
          }
        },
        onReconnect: () => {
          if (!cancelled) {
            void loadWorkflowSnapshot(activeProjectId, activeWorkflowId);
          }
        },
        onTerminal: () => {
          if (!cancelled) {
            void loadWorkflowSnapshot(activeProjectId, activeWorkflowId);
            void checkHealthAndOverview();
          }
        },
      });
      sseHandleRef.current = handle;
    };

    void initWorkflowAndStream();

    return () => {
      cancelled = true;
      if (sseHandleRef.current) {
        sseHandleRef.current.close();
        sseHandleRef.current = null;
      }
    };
  }, [activeProjectId, activeWorkflowId, loadWorkflowSnapshot, checkHealthAndOverview]);

  const handleSelectProject = async (projectId: string) => {
    setActiveProjectId(projectId);
    setFileContents({});
    setFileError(null);
    const localMatch = workflows.find((w) => w.project_id === projectId);
    if (localMatch) {
      setActiveWorkflowId(localMatch.id);
      return;
    }
    try {
      const projWorkflows = await factoryApiClient.listProjectWorkflows(projectId);
      setActiveWorkflowId(projWorkflows[0]?.id ?? null);
    } catch {
      setActiveWorkflowId(null);
    }
  };

  const handleCreateProject = async (input: ProjectCreationInput) => {
    setIsSubmitting(true);
    setSubmitError(null);
    try {
      const combinedPrompt = input.additionalRequirements
        ? `${input.description}\n\nAdditional Requirements (${input.targetLanguage}, ${input.framework}, ${input.database}): ${input.additionalRequirements}`
        : input.description;

      const targetStack =
        input.targetLanguage === 'typescript'
          ? `typescript_${input.framework}_${input.database}`
          : `${input.framework}_${input.database}`;

      const { workflow } = await factoryApiClient.createAndStartWorkflow({
        name: input.name,
        prompt: combinedPrompt.slice(0, 4000),
        target_stack: targetStack,
        max_retries: input.maxRetries,
        require_approval: Boolean(input.requireApproval),
      });

      setFileContents({});
      setFileError(null);
      setActiveProjectId(workflow.project_id);
      setActiveWorkflowId(workflow.id);
      setActivePage('workflow');
      await checkHealthAndOverview();
    } catch (err) {
      const msg =
        err instanceof ApiError
          ? err.message
          : 'Failed to create or start workflow on backend.';
      setSubmitError(msg);
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleCancelWorkflow = async () => {
    if (!activeWorkflowId || !activeProjectId) return;
    setIsCancelling(true);
    try {
      await factoryApiClient.cancelWorkflow(activeWorkflowId);
      await loadWorkflowSnapshot(activeProjectId, activeWorkflowId);
      await checkHealthAndOverview();
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : 'Failed to cancel workflow.';
      setSseError(msg);
    } finally {
      setIsCancelling(false);
    }
  };

  const handleLoadFile = async (relativePath: string) => {
    if (!activeProjectId) return;
    setIsLoadingFile(true);
    setFileError(null);
    try {
      const res = await factoryApiClient.readProjectFile(activeProjectId, relativePath);
      setFileContents((prev) => ({ ...prev, [relativePath]: res.content }));
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : 'Failed to read workspace file.';
      setFileError(msg);
    } finally {
      setIsLoadingFile(false);
    }
  };

  const handleRefreshAll = async () => {
    await checkHealthAndOverview();
    if (activeProjectId && activeWorkflowId) {
      await loadWorkflowSnapshot(activeProjectId, activeWorkflowId);
    }
  };

  const handleApproveOperation = async (approval: ApprovalRecordDTO, note: string) => {
    if (!activeProjectId || !activeWorkflowId) return;
    setIsSubmittingApproval(true);
    setApprovalError(null);
    try {
      await factoryApiClient.approveOperation(approval.id, {
        decision_note: note.trim() || undefined,
        expected_payload_hash: approval.payload_hash,
        workflow_id: approval.workflow_id,
      });
      await loadWorkflowSnapshot(activeProjectId, activeWorkflowId);
      await checkHealthAndOverview();
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : 'Failed to approve operation.';
      setApprovalError(msg);
      await loadWorkflowSnapshot(activeProjectId, activeWorkflowId);
    } finally {
      setIsSubmittingApproval(false);
    }
  };

  const handleRejectOperation = async (approval: ApprovalRecordDTO, note: string) => {
    if (!activeProjectId || !activeWorkflowId) return;
    setIsSubmittingApproval(true);
    setApprovalError(null);
    try {
      await factoryApiClient.rejectOperation(approval.id, {
        decision_note: note.trim() || undefined,
        expected_payload_hash: approval.payload_hash,
        workflow_id: approval.workflow_id,
      });
      await loadWorkflowSnapshot(activeProjectId, activeWorkflowId);
      await checkHealthAndOverview();
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : 'Failed to reject operation.';
      setApprovalError(msg);
      await loadWorkflowSnapshot(activeProjectId, activeWorkflowId);
    } finally {
      setIsSubmittingApproval(false);
    }
  };

  const activeProject = useMemo(
    () => projects.find((p) => p.id === activeProjectId) ?? null,
    [projects, activeProjectId]
  );

  const stages = useMemo(
    () => (workflowDetail ? mapWorkflowToStages(workflowDetail, tasks) : []),
    [workflowDetail, tasks]
  );

  const testReports = useMemo(
    () => (workflowDetail ? mapTestReports(workflowDetail.test_reports) : []),
    [workflowDetail]
  );

  const logs = useMemo(() => mapEventsToLogs(events), [events]);

  const renderPage = () => {
    switch (activePage) {
      case 'create':
        return (
          <CreateProjectPage
            settings={settings}
            isSubmitting={isSubmitting}
            submitError={submitError}
            onCreateProject={handleCreateProject}
          />
        );
      case 'dashboard':
        return (
          <DashboardPage
            projects={projects}
            stats={stats}
            activeProject={activeProject}
            workflowDetail={workflowDetail}
            stages={stages}
            approvals={approvals}
            workspaceFiles={workspaceFiles}
            artifacts={artifacts}
            events={events}
            isLoading={isLoadingWorkspace}
            loadError={loadError}
            onSelectProject={(id) => void handleSelectProject(id)}
            onNavigate={setActivePage}
          />
        );
      case 'workflow':
        return (
          <WorkflowMonitorPage
            workflowDetail={workflowDetail}
            stages={stages}
            logs={logs}
            approvals={approvals}
            isSubmittingApproval={isSubmittingApproval}
            approvalError={approvalError}
            sseState={sseState}
            sseError={sseError}
            isCancelling={isCancelling}
            onApprove={handleApproveOperation}
            onReject={handleRejectOperation}
            onCancelWorkflow={() => void handleCancelWorkflow()}
            onRefresh={() => void handleRefreshAll()}
          />
        );
      case 'files':
        return (
          <FilesExplorerPage
            projectId={activeProjectId}
            filePaths={workspaceFiles}
            fileContents={fileContents}
            isLoadingFile={isLoadingFile}
            fileError={fileError}
            onLoadFile={handleLoadFile}
            onRefreshFiles={() => void handleRefreshAll()}
          />
        );
      case 'testing':
        return <TestingResultsPage reports={testReports} />;
      case 'debugging':
        return <DebuggingResultsPage reports={debugReports} />;
      case 'documentation':
        return <DocumentationPage documentation={documentation} />;
      case 'settings':
        return (
          <SettingsPage
            settings={settings}
            backendHealth={backendHealth}
            backendConnected={backendConnected}
            healthError={loadError}
            onUpdateSettings={setSettings}
            onTestBackendConnection={checkHealthAndOverview}
          />
        );
      default:
        return null;
    }
  };

  return (
    <div className="flex h-screen overflow-hidden">
      <Sidebar
        activePage={activePage}
        onSelectPage={setActivePage}
        projects={projects}
        activeProjectId={activeProjectId}
        onSelectProject={(id) => void handleSelectProject(id)}
        backendConnected={backendConnected}
        geminiConfigured={Boolean(backendHealth?.gemini_configured)}
        mobileOpen={mobileOpen}
        onCloseMobile={() => setMobileOpen(false)}
      />

      <div className="flex min-w-0 flex-1 flex-col overflow-hidden">
        <TopBar
          activeProject={activeProject}
          workflowState={workflowDetail?.current_state ?? null}
          pageTitle={PAGE_TITLES[activePage]}
          theme={settings.theme}
          backendConnected={backendConnected}
          sseState={sseState}
          isRefreshing={isLoadingWorkspace}
          onRefresh={() => void handleRefreshAll()}
          onToggleTheme={() =>
            setSettings((prev) => ({
              ...prev,
              theme: prev.theme === 'dark' ? 'light' : 'dark',
            }))
          }
          onOpenMobileMenu={() => setMobileOpen(true)}
        />

        <main className="flex-1 overflow-y-auto p-4 sm:p-6">
          {renderPage()}
        </main>
      </div>
    </div>
  );
};

export default App;
