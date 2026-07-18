"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { labJson } from "@/lib/lab-api";

export type LabMode = "simple" | "expert";

export type LabProject = {
  id: string;
  name: string;
  objective: string;
  mode: LabMode;
  task_type?: "classification" | "regression";
  dataset_id?: string;
  status: string;
  settings: Record<string, unknown> & {
    selected_model_experiment_id?: string;
    selected_verification_report_id?: string;
    selected_inference_id?: string;
  };
  warnings: string[];
  updated_at: string;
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
  projectId?: string;
  datasetId?: string;
  modelExperimentId?: string;
  verificationReportId?: string;
  mode: LabMode;
  loading: boolean;
  error?: string;
  selectProject: (project?: LabProject) => void;
  setDatasetId: (value?: string) => void;
  setModelExperimentId: (value?: string) => void;
  setVerificationReportId: (value?: string) => void;
  setMode: (value: LabMode) => void;
  setError: (value?: string) => void;
  refreshProjects: () => Promise<void>;
};

const CompleteLabContext = createContext<CompleteLabValue | null>(null);
const STORAGE = "evolens.complete-lab.v1";

type StoredState = {
  projectId?: string;
  datasetId?: string;
  modelExperimentId?: string;
  verificationReportId?: string;
  mode?: LabMode;
};

export function CompleteLabProvider({ children }: { children: React.ReactNode }) {
  const [capabilities, setCapabilities] = useState<CapabilityManifest>();
  const [projects, setProjects] = useState<LabProject[]>([]);
  const [projectId, setProjectId] = useState<string>();
  const [datasetId, setDatasetIdState] = useState<string>();
  const [modelExperimentId, setModelExperimentIdState] = useState<string>();
  const [verificationReportId, setVerificationReportIdState] = useState<string>();
  const [mode, setModeState] = useState<LabMode>("simple");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string>();
  const [hydrated, setHydrated] = useState(false);

  const refreshProjects = useCallback(async () => {
    const values = await labJson<LabProject[]>("/lab/projects");
    setProjects(values);
  }, []);

  useEffect(() => {
    const hydrationTimer = window.setTimeout(() => {
      try {
        const stored = JSON.parse(window.localStorage.getItem(STORAGE) ?? "{}") as StoredState;
        setProjectId(stored.projectId);
        setDatasetIdState(stored.datasetId);
        setModelExperimentIdState(stored.modelExperimentId);
        setVerificationReportIdState(stored.verificationReportId);
        if (stored.mode === "simple" || stored.mode === "expert") setModeState(stored.mode);
      } catch {
        window.localStorage.removeItem(STORAGE);
      }
      setHydrated(true);
    }, 0);
    Promise.all([
      labJson<CapabilityManifest>("/lab/capabilities"),
      labJson<LabProject[]>("/lab/projects"),
    ])
      .then(([manifest, values]) => {
        setCapabilities(manifest);
        setProjects(values);
      })
      .catch((caught: unknown) =>
        setError(caught instanceof Error ? caught.message : "The laboratory API is unavailable."),
      )
      .finally(() => setLoading(false));
    return () => window.clearTimeout(hydrationTimer);
  }, [refreshProjects]);

  useEffect(() => {
    if (!hydrated) return;
    window.localStorage.setItem(
      STORAGE,
      JSON.stringify({ projectId, datasetId, modelExperimentId, verificationReportId, mode }),
    );
  }, [datasetId, hydrated, mode, modelExperimentId, projectId, verificationReportId]);

  const currentProject = projects.find((project) => project.id === projectId);

  const resolvedModelExperimentId =
    modelExperimentId ?? currentProject?.settings.selected_model_experiment_id;
  const resolvedVerificationReportId =
    verificationReportId ?? currentProject?.settings.selected_verification_report_id;

  const selectProject = useCallback((project?: LabProject) => {
    setProjectId(project?.id);
    setDatasetIdState(project?.dataset_id);
    setModelExperimentIdState(project?.settings.selected_model_experiment_id);
    setVerificationReportIdState(project?.settings.selected_verification_report_id);
    if (project?.mode) setModeState(project.mode);
  }, []);
  const setDatasetId = useCallback((value?: string) => setDatasetIdState(value), []);
  const setModelExperimentId = useCallback(
    (value?: string) => setModelExperimentIdState(value),
    [],
  );
  const setVerificationReportId = useCallback(
    (value?: string) => setVerificationReportIdState(value),
    [],
  );
  const setMode = useCallback((value: LabMode) => setModeState(value), []);

  const value = useMemo<CompleteLabValue>(
    () => ({
      capabilities,
      projects,
      currentProject,
      projectId,
      datasetId,
      modelExperimentId: resolvedModelExperimentId,
      verificationReportId: resolvedVerificationReportId,
      mode,
      loading,
      error,
      selectProject,
      setDatasetId,
      setModelExperimentId,
      setVerificationReportId,
      setMode,
      setError,
      refreshProjects,
    }),
    [
      capabilities,
      currentProject,
      datasetId,
      error,
      loading,
      mode,
      projectId,
      projects,
      refreshProjects,
      resolvedModelExperimentId,
      resolvedVerificationReportId,
      selectProject,
      setDatasetId,
      setMode,
      setModelExperimentId,
      setVerificationReportId,
    ],
  );
  return <CompleteLabContext.Provider value={value}>{children}</CompleteLabContext.Provider>;
}

export function useCompleteLab() {
  const value = useContext(CompleteLabContext);
  if (!value) throw new Error("useCompleteLab must be used inside CompleteLabProvider");
  return value;
}
