"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { strToU8, zipSync } from "fflate";
import {
  API_URL,
  api,
  getObject,
  getString,
  normalizeBaseline,
  normalizeCandidate,
  normalizeGeneration,
  normalizeScientist,
  normalizeSpatial,
  type DemoPayload,
} from "@/lib/api";
import { DATASET_GALLERY, DEFAULT_CONFIG, EMPTY_SCIENTIST } from "@/lib/gallery-data";
import type {
  Baseline,
  Candidate,
  DatasetStory,
  DatasetSummary,
  EvolutionConfig,
  Generation,
  InstallStatus,
  RunPhase,
  RunSource,
  ScientistReport,
  SpatialArtifact,
} from "@/lib/types";
import { createContext, useContext } from "react";

type ApiStatus = "checking" | "online" | "offline";

type LabContextValue = {
  apiStatus: ApiStatus;
  apiUrl: string;
  selectedStory: DatasetStory;
  installStatus: Record<DatasetStory["id"], InstallStatus>;
  dataset?: DatasetSummary;
  config: EvolutionConfig;
  phase: RunPhase;
  source: RunSource;
  runId?: string;
  artifactLabel?: string;
  generations: Generation[];
  candidates: Candidate[];
  baselines: Baseline[];
  spatial: SpatialArtifact;
  selectedCandidate?: Candidate;
  scientist: ScientistReport;
  proposalId?: string;
  privateSummaryApproved: boolean;
  error?: string;
  selectStory: (id: DatasetStory["id"]) => void;
  updateConfig: (patch: Partial<EvolutionConfig>) => void;
  uploadDataset: (
    file: File,
    columns: { target: string; group?: string; sampleId?: string },
  ) => Promise<boolean>;
  openWinningDemo: () => Promise<boolean>;
  launchLiveRun: () => Promise<boolean>;
  cancelRun: () => Promise<void>;
  selectCandidate: (id: string) => void;
  requestScientist: () => Promise<boolean>;
  approveScientist: () => Promise<boolean>;
  executeScientist: () => Promise<boolean>;
  setPrivateSummaryApproved: (approved: boolean) => void;
  exportPackage: () => Promise<"server" | "local" | false>;
  clearError: () => void;
};

const LabContext = createContext<LabContextValue | null>(null);

function readRunId(raw: Record<string, unknown>): string | undefined {
  return getString(raw.id ?? raw.run_id) || undefined;
}

export function LabProvider({ children }: { children: React.ReactNode }) {
  const [apiStatus, setApiStatus] = useState<ApiStatus>("checking");
  const [selectedStory, setSelectedStory] = useState(DATASET_GALLERY[0]);
  const [installStatus, setInstallStatus] = useState<Record<DatasetStory["id"], InstallStatus>>({
    hypso1: "not-installed",
    ossl: "not-installed",
  });
  const [dataset, setDataset] = useState<DatasetSummary>();
  const [config, setConfig] = useState(DEFAULT_CONFIG);
  const [phase, setPhase] = useState<RunPhase>("idle");
  const [source, setSource] = useState<RunSource>("none");
  const [runId, setRunId] = useState<string>();
  const [artifactLabel, setArtifactLabel] = useState<string>();
  const [generations, setGenerations] = useState<Generation[]>([]);
  const [candidates, setCandidates] = useState<Candidate[]>([]);
  const [baselines, setBaselines] = useState<Baseline[]>([]);
  const [spatial, setSpatial] = useState<SpatialArtifact>({});
  const [selectedCandidateId, setSelectedCandidateId] = useState<string>();
  const [scientist, setScientist] = useState<ScientistReport>(EMPTY_SCIENTIST);
  const [proposalId, setProposalId] = useState<string>();
  const [privateSummaryApproved, setPrivateSummaryApproved] = useState(false);
  const [error, setError] = useState<string>();
  const eventSourceRef = useRef<EventSource | null>(null);
  const pollRef = useRef<number | null>(null);

  const stopStreaming = useCallback(() => {
    eventSourceRef.current?.close();
    eventSourceRef.current = null;
    if (pollRef.current !== null) window.clearInterval(pollRef.current);
    pollRef.current = null;
  }, []);

  useEffect(() => {
    let active = true;
    api.health()
      .then(async () => {
        if (!active) return;
        setApiStatus("online");
        const records = await api.listDatasets();
        if (!active) return;
        const next = { hypso1: "not-installed", ossl: "not-installed" } as Record<DatasetStory["id"], InstallStatus>;
        for (const raw of records) {
          const record = getObject(raw);
          const id = getString(record.id);
          const key = id.startsWith("hypso1") ? "hypso1" : id.startsWith("ossl") ? "ossl" : undefined;
          if (key) next[key] = record.installed === true ? "ready" : "not-installed";
        }
        setInstallStatus(next);
      })
      .catch(() => active && setApiStatus("offline"));
    return () => {
      active = false;
      stopStreaming();
    };
  }, [stopStreaming]);

  const applyDemo = useCallback((payload: DemoPayload) => {
    setDataset(payload.dataset);
    if (payload.config) setConfig(payload.config);
    setRunId(payload.runId);
    setCandidates(payload.candidates);
    setSelectedCandidateId(payload.candidates[0]?.id);
    setBaselines(payload.baselines);
    setGenerations(payload.generations);
    setSpatial(payload.spatial);
    if (payload.scientist) setScientist(payload.scientist);
    setArtifactLabel(payload.artifactLabel);
    const hasMeasuredResult = payload.candidates.length > 0;
    setPhase(hasMeasuredResult ? "complete" : "ready");
    setSource(hasMeasuredResult ? "precomputed" : "none");
  }, []);

  const openWinningDemo = useCallback(async () => {
    setError(undefined);
    setPhase("loading");
    setInstallStatus((status) => ({ ...status, [selectedStory.id]: "installing" }));
    try {
      const payload = await api.initializeDemo(selectedStory.id);
      applyDemo(payload);
      setInstallStatus((status) => ({ ...status, [selectedStory.id]: "ready" }));
      setApiStatus("online");
      return true;
    } catch (caught) {
      setApiStatus("offline");
      setPhase("error");
      setInstallStatus((status) => ({ ...status, [selectedStory.id]: "error" }));
      setError(
        caught instanceof Error
          ? `The public artifact could not be prepared: ${caught.message}`
          : "The public artifact could not be prepared.",
      );
      return false;
    }
  }, [applyDemo, selectedStory.id]);

  const refreshRun = useCallback(async (activeRunId: string) => {
    const raw = await api.getRun(activeRunId);
    const task = dataset?.task ?? selectedStory.task;
    const rawGenerations = Array.isArray(raw.generations) ? raw.generations : [];
    const nextGenerations = rawGenerations
      .map((item, index) => normalizeGeneration(item, index))
      .filter((item): item is Generation => Boolean(item));
    if (nextGenerations.length) setGenerations(nextGenerations);
    const rawCandidates = Array.isArray(raw.candidates) ? raw.candidates : [];
    const nextCandidates = rawCandidates
      .map((item, index) => normalizeCandidate(item, index, task))
      .filter((item): item is Candidate => Boolean(item));
    if (nextCandidates.length) {
      setCandidates(nextCandidates);
      setSelectedCandidateId((selected) => selected ?? nextCandidates[0].id);
    }
    const rawBaselines = Array.isArray(raw.baselines) ? raw.baselines : [];
    const nextBaselines = rawBaselines
      .map((item) => normalizeBaseline(item, task))
      .filter((item): item is Baseline => Boolean(item));
    if (nextBaselines.length) setBaselines(nextBaselines);
    if (raw.spatial) setSpatial(normalizeSpatial(raw.spatial));
    const status = getString(raw.status ?? raw.phase).toLowerCase();
    if (["complete", "completed", "succeeded"].includes(status)) {
      setPhase("complete");
      stopStreaming();
    } else if (["failed", "error", "cancelled", "canceled"].includes(status)) {
      setPhase(status.startsWith("cancel") ? "ready" : "error");
      stopStreaming();
    }
  }, [dataset?.task, selectedStory.task, stopStreaming]);

  const startStream = useCallback((activeRunId: string) => {
    stopStreaming();
    const stream = new EventSource(`${API_URL}/runs/${encodeURIComponent(activeRunId)}/events`);
    eventSourceRef.current = stream;
    let receivedEvent = false;
    const consume = (event: MessageEvent<string>) => {
      receivedEvent = true;
      try {
        const parsed = JSON.parse(event.data) as unknown;
        const generation = normalizeGeneration(parsed, generations.length);
        if (generation) {
          setGenerations((items) => {
            const withoutDuplicate = items.filter((item) => item.generation !== generation.generation);
            return [...withoutDuplicate, generation].sort((a, b) => a.generation - b.generation);
          });
        }
        const envelope = getObject(parsed);
        const status = getString(envelope.status ?? envelope.type).toLowerCase();
        if (["complete", "completed", "run_completed"].includes(status)) void refreshRun(activeRunId);
      } catch {
        // Ignore SSE keep-alive messages that are not JSON payloads.
      }
    };
    stream.onmessage = consume;
    stream.addEventListener("generation", consume as EventListener);
    stream.addEventListener("complete", () => void refreshRun(activeRunId));
    stream.onerror = () => {
      stream.close();
      eventSourceRef.current = null;
      if (!receivedEvent && pollRef.current === null) {
        void refreshRun(activeRunId);
        pollRef.current = window.setInterval(() => void refreshRun(activeRunId), 2_000);
      }
    };
  }, [generations.length, refreshRun, stopStreaming]);

  const launchLiveRun = useCallback(async () => {
    setError(undefined);
    if (!dataset) {
      setError("Prepare a public dataset or validate a local upload before launching.");
      return false;
    }
    try {
      const created = await api.createRun(dataset.id, config);
      const activeRunId = readRunId(created);
      if (!activeRunId) throw new Error("The API did not return a run ID.");
      setRunId(activeRunId);
      setSource("live");
      setPhase("running");
      setGenerations([]);
      setCandidates([]);
      setBaselines([]);
      setSelectedCandidateId(undefined);
      await api.startRun(activeRunId);
      startStream(activeRunId);
      return true;
    } catch (caught) {
      setPhase("error");
      setError(caught instanceof Error ? caught.message : "The live run could not be started.");
      return false;
    }
  }, [config, dataset, startStream]);

  const uploadDataset = useCallback(async (
    file: File,
    columns: { target: string; group?: string; sampleId?: string },
  ) => {
    setError(undefined);
    setPhase("loading");
    try {
      const uploaded = await api.uploadDataset(file, columns);
      stopStreaming();
      setDataset(uploaded);
      setRunId(undefined);
      setArtifactLabel(undefined);
      setCandidates([]);
      setBaselines([]);
      setGenerations([]);
      setSpatial({});
      setSelectedCandidateId(undefined);
      setScientist(EMPTY_SCIENTIST);
      setProposalId(undefined);
      setPrivateSummaryApproved(false);
      setSource("none");
      setPhase("ready");
      return true;
    } catch (caught) {
      setPhase("error");
      setError(caught instanceof Error ? caught.message : "The local dataset could not be validated.");
      return false;
    }
  }, [stopStreaming]);

  const cancelRun = useCallback(async () => {
    if (!runId) return;
    try {
      await api.cancelRun(runId);
      stopStreaming();
      setPhase("ready");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "The run could not be cancelled.");
    }
  }, [runId, stopStreaming]);

  const requestScientist = useCallback(async () => {
    if (!runId || candidates.length === 0) {
      setError("A measured run result is required before requesting a scientist proposal.");
      return false;
    }
    setError(undefined);
    try {
      const raw = await api.propose(runId, {
        task: dataset?.task,
        candidate_id: selectedCandidateId,
        validation_metrics: candidates.find((candidate) => candidate.id === selectedCandidateId)?.validation,
        note: "Compact aggregate evidence only; no raw spectra or held-out test records.",
        explicit_private_summary_approval:
          dataset?.kind === "uploaded" ? privateSummaryApproved : false,
      });
      const report = normalizeScientist(raw);
      if (!report) throw new Error("The scientist response did not match the proposal schema.");
      setScientist(report);
      setProposalId(getString(raw.id ?? raw.proposal_id) || undefined);
      return true;
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "The proposal could not be created.");
      return false;
    }
  }, [candidates, dataset, privateSummaryApproved, runId, selectedCandidateId]);

  const approveScientist = useCallback(async () => {
    if (!proposalId) return false;
    try {
      const raw = await api.approveProposal(proposalId);
      setScientist((report) => normalizeScientist(raw) ?? { ...report, approved: true });
      return true;
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "The proposal could not be approved.");
      return false;
    }
  }, [proposalId]);

  const executeScientist = useCallback(async () => {
    if (!proposalId || !scientist.approved) return false;
    try {
      const raw = await api.executeProposal(proposalId);
      setScientist((report) => normalizeScientist(raw) ?? { ...report, executed: true });
      return true;
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "The experiment could not be executed.");
      return false;
    }
  }, [proposalId, scientist.approved]);

  const exportPackage = useCallback(async (): Promise<"server" | "local" | false> => {
    const candidate = candidates.find((item) => item.id === selectedCandidateId);
    if (!candidate || !dataset || !runId) {
      setError("A measured candidate is required before export.");
      return false;
    }
    try {
      const raw = await api.createExport(runId);
      const downloadUrl = getString(raw.download_url);
      if (downloadUrl) {
        window.location.assign(downloadUrl.startsWith("http") ? downloadUrl : `${API_URL}${downloadUrl}`);
        return "server";
      }
    } catch {
      // The safe browser export below contains only JSON/CSV/text, never an unsafe model pickle.
    }

    const spec = {
      format: "evolens.sensor.v1",
      candidate_id: candidate.id,
      genome_hash: candidate.genomeHash,
      channels: candidate.channels,
      notice: "Candidate virtual sensor. Physical validation and optical-engineering review required.",
    };
    const curves = ["channel_id,center_nm,fwhm_nm,exposure", ...candidate.channels.map((channel) =>
      `${channel.id},${channel.center},${channel.fwhm},${channel.exposure}`,
    )].join("\n");
    const manifest = {
      run_id: runId,
      dataset_id: dataset.id,
      dataset_provenance: dataset.provenance,
      source,
      artifact_label: artifactLabel,
      configuration: config,
      api_url: API_URL,
    };
    const limitations = "# Limitations\n\nThis package describes a candidate virtual sensor. Gaussian responses and manufacturing penalties are simplified proxies. Fabrication, calibration, environmental validation, and optical-engineering review remain necessary.\n";
    const files: Record<string, Uint8Array> = {
      "sensor_spec.json": strToU8(JSON.stringify(spec, null, 2)),
      "response_curves.csv": strToU8(curves),
      "metrics.json": strToU8(JSON.stringify({ validation: candidate.validation, test: candidate.test ?? null }, null, 2)),
      "robustness_report.json": strToU8(JSON.stringify({ robustness: candidate.validation.robustness ?? null }, null, 2)),
      "run_manifest.json": strToU8(JSON.stringify(manifest, null, 2)),
      "model_card.md": strToU8("# EvoLens candidate model card\n\nMetrics in this package were returned by the EvoLens API for this run.\n"),
      "limitations.md": strToU8(limitations),
      "calibration_example.py": strToU8("# Validate wavelength calibration against the exported channel specification before use.\n"),
      "inference_example.py": strToU8("# Request a safe serialized inference artifact from the EvoLens API for production use.\n"),
      "experiment_lineage.json": strToU8(JSON.stringify({ parents: candidate.parents, mutation: candidate.mutation }, null, 2)),
      "README.md": strToU8("# EvoLens export\n\nReproducible candidate virtual-sensor specification and measured run manifest.\n"),
    };
    const blob = new Blob([zipSync(files)], { type: "application/zip" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `${selectedStory.eyeName.toLowerCase().replaceAll(" ", "-")}.evolens.zip`;
    link.click();
    URL.revokeObjectURL(url);
    return "local";
  }, [artifactLabel, candidates, config, dataset, runId, selectedCandidateId, selectedStory.eyeName, source]);

  const selectedCandidate = candidates.find((candidate) => candidate.id === selectedCandidateId);
  const value = useMemo<LabContextValue>(() => ({
    apiStatus,
    apiUrl: API_URL,
    selectedStory,
    installStatus,
    dataset,
    config,
    phase,
    source,
    runId,
    artifactLabel,
    generations,
    candidates,
    baselines,
    spatial,
    selectedCandidate,
    scientist,
    proposalId,
    privateSummaryApproved,
    error,
    selectStory: (id) => {
      const story = DATASET_GALLERY.find((item) => item.id === id);
      if (!story) return;
      setSelectedStory(story);
      setDataset(undefined);
      setPhase("idle");
      setSource("none");
      setCandidates([]);
      setBaselines([]);
      setGenerations([]);
      setScientist(EMPTY_SCIENTIST);
      setProposalId(undefined);
      setPrivateSummaryApproved(false);
      setError(undefined);
    },
    updateConfig: (patch) => setConfig((current) => ({ ...current, ...patch })),
    uploadDataset,
    openWinningDemo,
    launchLiveRun,
    cancelRun,
    selectCandidate: setSelectedCandidateId,
    requestScientist,
    approveScientist,
    executeScientist,
    setPrivateSummaryApproved,
    exportPackage,
    clearError: () => setError(undefined),
  }), [
    apiStatus, selectedStory, installStatus, dataset, config, phase, source, runId, artifactLabel,
    generations, candidates, baselines, spatial, selectedCandidate, scientist, proposalId,
    privateSummaryApproved, error,
    openWinningDemo, launchLiveRun, cancelRun, requestScientist, approveScientist, executeScientist,
    exportPackage, uploadDataset,
  ]);

  return <LabContext.Provider value={value}>{children}</LabContext.Provider>;
}

export function useLab() {
  const value = useContext(LabContext);
  if (!value) throw new Error("useLab must be used inside LabProvider");
  return value;
}
