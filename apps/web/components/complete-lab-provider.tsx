"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { labJson } from "@/lib/lab-api";
import { HOSTED_REFERENCE } from "@/lib/deployment";

export type LabMode = "simple" | "expert";

export type NextAction = { label: string; href: string };

export type LabProject = {
  id: string;
  name: string;
  objective: string;
  mode: LabMode;
  task_type?: "classification" | "regression";
  dataset_id?: string;
  status: string;
  settings: Record<string, unknown> & {
    selected_sensor_design_id?: string;
    selected_model_id?: string;
    selected_verification_id?: string;
    latest_inference_id?: string;
    selected_export_id?: string;
  };
  warnings: string[];
  archived: boolean;
  current_stage?: string;
  recommended_next_action?: NextAction;
  updated_at: string;
};

export type ChannelVersion = {
  id: string;
  project_id?: string;
  dataset_id: string;
  dataset_version_id?: string;
  preprocessing_version_id?: string;
  split_version_id?: string;
  method: string;
  status: string;
  relationship_status: "linked" | "legacy_unlinked" | string;
  transformed_input_checksum?: string;
  response_curve?: Record<string, unknown>;
  assessment?: ResultAssessment;
  result?: Record<string, unknown> & {
    channels?: Array<{ center: number; fwhm: number; exposure: number; source_band_index?: number }>;
    validation_score?: number;
    validation_metrics?: Record<string, number>;
    test_metrics?: Record<string, number> | null;
    trace?: Array<Record<string, unknown>>;
    split?: Record<string, unknown>;
  };
  created_at: string;
};

export type ModelVersion = {
  id: string;
  project_id?: string;
  dataset_id: string;
  dataset_version_id?: string;
  preprocessing_version_id?: string;
  split_version_id?: string;
  model_name: string;
  status: string;
  input_mode: "full_spectrum" | "selected_virtual_sensor" | "legacy_unlinked" | string;
  sensor_design_id?: string;
  relationship_status: string;
  transformed_input_checksum?: string;
  reference_model_id?: string;
  result?: Record<string, unknown>;
  artifact_available: boolean;
  created_at: string;
};

export type ResultAssessment = {
  policy_version: string;
  status: "Strong evidence" | "Promising" | "Uncertain" | "Fragile" | "Failed verification" | "Not evaluated";
  reasons: string[];
  factors?: Record<string, unknown>;
  physical_validation: false;
  recommended_action?: string;
};

export type ProjectAggregate = LabProject & {
  current_stage: string;
  recommended_next_action: NextAction;
  data_readiness: {
    ready: boolean;
    dataset?: Record<string, unknown> & { id: string; name?: string; status?: string };
  };
  selected_sensor_design?: ChannelVersion;
  selected_model?: ModelVersion;
  selected_verification?: {
    id: string;
    status: string;
    assessment?: ResultAssessment;
    report?: Record<string, unknown>;
  };
  latest_inference?: {
    id: string;
    status: string;
    result?: Record<string, unknown>;
    prediction_checksum?: string;
  };
  selected_export?: { id: string; status: string; artifact_checksum?: string };
  versions: {
    sensor_designs: ChannelVersion[];
    models: ModelVersion[];
    verification_reports: Array<Record<string, unknown> & { id: string; status: string }>;
    inference_runs: Array<Record<string, unknown> & { id: string; status: string }>;
    exports: Array<Record<string, unknown> & { id: string; status: string }>;
    channel_count_recommendations: Array<Record<string, unknown> & { id: string; status: string; selected_k?: number; selected_design_id?: string; result?: Record<string, unknown> }>;
    gpt_proposals: Array<Record<string, unknown> & { id: string; status: string }>;
  };
  legacy_unlinked: Record<string, string[]>;
  recent_activity: Array<Record<string, unknown> & { id: string; event_type: string; created_at: string }>;
  jobs: Array<Record<string, unknown> & { id: string; job_type: string; status: string; progress: number; stage: string }>;
};

export type CapabilityManifest = {
  formats: Array<{ format: string; suffixes: string[]; axes: string }>;
  models: Array<Record<string, unknown> & { id: string; family: string }>;
  channel_methods: Array<Record<string, unknown> & { id: string; family: string }>;
  tasks: string[];
  gpt: {
    mode: "live_ready" | "offline_sample";
    model: string;
    key_exposed_to_frontend: boolean;
    pricing_rates_configured: boolean;
    budget: Record<string, unknown>;
  };
};

type CompleteLabValue = {
  capabilities?: CapabilityManifest;
  projects: LabProject[];
  currentProject?: LabProject;
  aggregate?: ProjectAggregate;
  projectId?: string;
  datasetId?: string;
  modelExperimentId?: string;
  verificationReportId?: string;
  mode: LabMode;
  loading: boolean;
  aggregateLoading: boolean;
  error?: string;
  selectProject: (project?: LabProject) => void;
  setDatasetId: (value?: string) => void;
  setModelExperimentId: (value?: string) => void;
  setVerificationReportId: (value?: string) => void;
  setMode: (value: LabMode) => void;
  setError: (value?: string) => void;
  refreshProjects: () => Promise<void>;
  refreshProjectAggregate: (id?: string) => Promise<ProjectAggregate | undefined>;
};

const CompleteLabContext = createContext<CompleteLabValue | null>(null);
const STORAGE = "evolens.project-context.v2";

export function CompleteLabProvider({ children }: { children: React.ReactNode }) {
  const [capabilities, setCapabilities] = useState<CapabilityManifest>();
  const [projects, setProjects] = useState<LabProject[]>([]);
  const [aggregate, setAggregate] = useState<ProjectAggregate>();
  const [projectId, setProjectId] = useState<string>();
  const [temporaryDatasetId, setTemporaryDatasetId] = useState<string>();
  const [mode, setModeState] = useState<LabMode>("simple");
  const [loading, setLoading] = useState(true);
  const [aggregateLoading, setAggregateLoading] = useState(false);
  const [error, setError] = useState<string>();
  const [hydrated, setHydrated] = useState(false);

  const refreshProjectAggregate = useCallback(async (id?: string) => {
    const activeId = id ?? projectId;
    if (!activeId) {
      setAggregate(undefined);
      return undefined;
    }
    setAggregateLoading(true);
    try {
      const value = await labJson<ProjectAggregate>(`/lab/projects/${encodeURIComponent(activeId)}/aggregate`);
      setAggregate(value);
      setTemporaryDatasetId(undefined);
      setModeState(value.mode);
      return value;
    } catch (caught) {
      setAggregate(undefined);
      setError(caught instanceof Error ? caught.message : "The project evidence could not be loaded.");
      return undefined;
    } finally {
      setAggregateLoading(false);
    }
  }, [projectId]);

  const refreshProjects = useCallback(async () => {
    if (HOSTED_REFERENCE) {
      setProjects([]);
      return;
    }
    const values = await labJson<LabProject[]>("/lab/projects");
    setProjects(values);
    if (projectId) await refreshProjectAggregate(projectId);
  }, [projectId, refreshProjectAggregate]);

  useEffect(() => {
    let cancelled = false;
    async function initialize() {
      let stored: { projectId?: string; mode?: LabMode } = {};
      try {
        stored = JSON.parse(window.localStorage.getItem(STORAGE) ?? "{}") as typeof stored;
      } catch {
        window.localStorage.removeItem(STORAGE);
      }
      try {
        const [manifest, values] = await Promise.all([
          labJson<CapabilityManifest>("/lab/capabilities"),
          HOSTED_REFERENCE ? Promise.resolve([]) : labJson<LabProject[]>("/lab/projects"),
        ]);
        if (cancelled) return;
        const savedProject = values.find((project) => project.id === stored.projectId);
        setCapabilities(manifest);
        setProjects(values);
        setProjectId(savedProject?.id);
        if (stored.mode === "simple" || stored.mode === "expert") setModeState(stored.mode);
        if (savedProject) {
          try {
            const value = await labJson<ProjectAggregate>(`/lab/projects/${encodeURIComponent(savedProject.id)}/aggregate`);
            if (!cancelled) {
              setAggregate(value);
              setModeState(value.mode);
            }
          } catch (caught) {
            if (!cancelled) setError(caught instanceof Error ? caught.message : "The project evidence could not be loaded.");
          }
        }
      } catch (caught) {
        if (!cancelled) setError(caught instanceof Error ? caught.message : "The laboratory API is unavailable.");
      } finally {
        if (!cancelled) {
          setHydrated(true);
          setLoading(false);
        }
      }
    }
    void initialize();
    return () => { cancelled = true; };
  }, []);

  useEffect(() => {
    if (!hydrated) return;
    window.localStorage.setItem(STORAGE, JSON.stringify({ projectId, mode }));
  }, [hydrated, mode, projectId]);

  const selectedSummary = projects.find((project) => project.id === projectId);
  const currentProject = aggregate ?? selectedSummary;
  const datasetId = aggregate?.dataset_id ?? selectedSummary?.dataset_id ?? temporaryDatasetId;
  const modelExperimentId = aggregate?.selected_model?.id;
  const verificationReportId = aggregate?.selected_verification?.id;

  const selectProject = useCallback((project?: LabProject) => {
    setProjectId(project?.id);
    setAggregate(undefined);
    setTemporaryDatasetId(project?.dataset_id);
    if (project?.mode) setModeState(project.mode);
    if (project) void refreshProjectAggregate(project.id);
  }, [refreshProjectAggregate]);
  const setDatasetId = useCallback((value?: string) => setTemporaryDatasetId(value), []);
  const refreshAfterArtifact = useCallback(() => {
    void refreshProjectAggregate();
  }, [refreshProjectAggregate]);
  const setMode = useCallback((value: LabMode) => {
    setModeState(value);
    if (!projectId || HOSTED_REFERENCE) return;
    void labJson<ProjectAggregate>(`/lab/projects/${encodeURIComponent(projectId)}`, {
      method: "PATCH",
      body: JSON.stringify({ mode: value }),
    }).then(setAggregate).catch((caught: unknown) => {
      setError(caught instanceof Error ? caught.message : "The interface mode could not be saved.");
    });
  }, [projectId]);

  const value = useMemo<CompleteLabValue>(
    () => ({
      capabilities,
      projects,
      currentProject,
      aggregate,
      projectId,
      datasetId,
      modelExperimentId,
      verificationReportId,
      mode,
      loading,
      aggregateLoading,
      error,
      selectProject,
      setDatasetId,
      setModelExperimentId: refreshAfterArtifact,
      setVerificationReportId: refreshAfterArtifact,
      setMode,
      setError,
      refreshProjects,
      refreshProjectAggregate,
    }),
    [
      aggregate,
      aggregateLoading,
      capabilities,
      currentProject,
      datasetId,
      error,
      loading,
      mode,
      modelExperimentId,
      projectId,
      projects,
      refreshAfterArtifact,
      refreshProjectAggregate,
      refreshProjects,
      selectProject,
      setDatasetId,
      setMode,
      verificationReportId,
    ],
  );
  return <CompleteLabContext.Provider value={value}>{children}</CompleteLabContext.Provider>;
}

export function useCompleteLab() {
  const value = useContext(CompleteLabContext);
  if (!value) throw new Error("useCompleteLab must be used inside CompleteLabProvider");
  return value;
}
