import type {
  Baseline,
  Candidate,
  Channel,
  DatasetSummary,
  DeploymentProfile,
  EvolutionConfig,
  Generation,
  Metrics,
  ScientistReport,
  SpatialArtifact,
} from "./types";

export const API_URL = (
  process.env.NEXT_PUBLIC_API_BASE_URL ??
  process.env.NEXT_PUBLIC_API_URL ??
  "http://127.0.0.1:8000"
).replace(/\/$/, "");

type JsonObject = Record<string, unknown>;

const isObject = (value: unknown): value is JsonObject =>
  typeof value === "object" && value !== null && !Array.isArray(value);

const object = (value: unknown): JsonObject => (isObject(value) ? value : {});
const textValue = (value: unknown, fallback = "") =>
  typeof value === "string" ? value : fallback;
const numberValue = (value: unknown): number | undefined =>
  typeof value === "number" && Number.isFinite(value) ? value : undefined;

function metricFrom(raw: unknown, task: "regression" | "classification"): Metrics | undefined {
  const value = object(raw);
  if (task === "classification") {
    const primary = numberValue(value.balanced_accuracy ?? value.accuracy ?? value.f1_macro ?? value.primary);
    if (primary === undefined) return undefined;
    const secondary: Metrics["secondary"] = [];
    const f1 = numberValue(value.f1_macro);
    const accuracy = numberValue(value.accuracy);
    if (f1 !== undefined) secondary.push({ label: "Macro F1", value: f1 });
    if (accuracy !== undefined) secondary.push({ label: "Accuracy", value: accuracy });
    const perClass = Array.isArray(value.per_class) ? value.per_class.map((rawClass) => {
      const measuredClass = object(rawClass);
      const precision = numberValue(measuredClass.precision);
      const recall = numberValue(measuredClass.recall);
      const classF1 = numberValue(measuredClass.f1);
      const support = numberValue(measuredClass.support);
      if (precision === undefined || recall === undefined || classF1 === undefined || support === undefined) return undefined;
      return { label: textValue(measuredClass.label, "Class"), precision, recall, f1: classF1, support };
    }).filter((item): item is NonNullable<typeof item> => Boolean(item)) : undefined;
    return {
      task,
      primaryLabel: value.balanced_accuracy !== undefined ? "Balanced accuracy" : "Accuracy",
      primary,
      secondary,
      robustness: numberValue(value.robustness),
      confusionMatrix: numeric2D(value.confusion_matrix),
      perClass,
    };
  }

  const primary = numberValue(value.r2 ?? value.r_squared ?? value.primary);
  if (primary === undefined) return undefined;
  const secondary: Metrics["secondary"] = [];
  for (const [key, label] of [["rmse", "RMSE"], ["nrmse", "Normalized RMSE"], ["mae", "MAE"]] as const) {
    const metric = numberValue(value[key]);
    if (metric !== undefined) secondary.push({ label, value: metric });
  }
  return {
    task,
    primaryLabel: "Validation R²",
    primary,
    secondary,
    robustness: numberValue(value.robustness),
  };
}

export function normalizeDataset(raw: unknown, fallbackId: string): DatasetSummary {
  const value = object(raw);
  const wavelengthMetadata = object(value.wavelength_metadata);
  const task = value.task_type === "classification" || value.task === "classification" ? "classification" : "regression";
  return {
    id: textValue(value.id ?? value.dataset_id, fallbackId),
    name: textValue(value.name ?? value.title, fallbackId.toUpperCase()),
    samples: numberValue(value.samples ?? value.sample_count ?? value.n_samples),
    bands: numberValue(value.bands ?? value.band_count ?? value.n_bands),
    groups: numberValue(value.groups ?? value.group_count ?? value.n_groups),
    wavelengthMin: numberValue(value.wavelength_min ?? value.min_wavelength),
    wavelengthMax: numberValue(value.wavelength_max ?? value.max_wavelength),
    wavelengthVerified: wavelengthMetadata.can_display_nm === true,
    target: textValue(value.target ?? value.target_name, task === "classification" ? "class label" : "selected property"),
    kind: value.kind === "uploaded" ? "uploaded" : "public",
    task,
    provenance: textValue(value.provenance ?? value.source, "Public dataset manifest"),
  };
}

function normalizeChannel(raw: unknown, index: number): Channel | undefined {
  const value = object(raw);
  const center = numberValue(value.center ?? value.center_nm ?? value.center_wavelength);
  const fwhm = numberValue(value.fwhm ?? value.fwhm_nm ?? value.width);
  if (center === undefined || fwhm === undefined) return undefined;
  const colors = ["#6d9bff", "#4be0ac", "#ff9b62", "#c77cff", "#f5d55d", "#4bd9ea"];
  return {
    id: textValue(value.id, `C${index + 1}`),
    center,
    fwhm,
    exposure: numberValue(value.exposure ?? value.exposure_weight) ?? 1,
    color: textValue(value.color, colors[index % colors.length]),
    label: textValue(value.label, `Channel ${index + 1}`),
  };
}

export function normalizeCandidate(raw: unknown, index: number, task: "regression" | "classification"): Candidate | undefined {
  const value = object(raw);
  const channelsRaw = Array.isArray(value.channels)
    ? value.channels
    : Array.isArray(object(value.genome).channels)
      ? (object(value.genome).channels as unknown[])
      : [];
  const channels = channelsRaw.map(normalizeChannel).filter((channel): channel is Channel => Boolean(channel));
  const validation = metricFrom(value.validation ?? value.validation_metrics ?? value.metrics, task);
  if (channels.length === 0 || !validation) return undefined;
  return {
    id: textValue(value.id ?? value.candidate_id, `candidate-${index + 1}`),
    rank: numberValue(value.rank ?? value.pareto_rank) ?? index + 1,
    genomeHash: textValue(value.genome_hash ?? value.hash, "Not reported"),
    channels,
    validation,
    test: metricFrom(value.test ?? value.test_metrics, task),
    overlap: numberValue(value.overlap ?? value.spectral_overlap) ?? 0,
    manufacturingPenalty: numberValue(value.manufacturing_penalty) ?? 0,
    parents: Array.isArray(value.parents) ? value.parents.map((parent) => String(parent)) : [],
    mutation: textValue(value.mutation ?? value.lineage_event, "Lineage not reported"),
  };
}

export function normalizeBaseline(raw: unknown, task: "regression" | "classification"): Baseline | undefined {
  const value = object(raw);
  const metrics = metricFrom(value.metrics ?? value, task);
  if (!metrics) return undefined;
  return {
    name: textValue(value.name ?? value.baseline, "Baseline"),
    detail: textValue(value.detail ?? value.description, "Identical isolated split"),
    primaryLabel: metrics.primaryLabel,
    primary: metrics.primary,
    secondaryLabel: metrics.secondary[0]?.label,
    secondary: metrics.secondary[0]?.value,
    accent: Boolean(value.accent ?? value.selected),
  };
}

export function normalizeGeneration(raw: unknown, fallbackGeneration = 0): Generation | undefined {
  const value = object(raw);
  const primary = numberValue(value.primary_metric ?? value.best_validation_score ?? value.best_validation ?? value.best_r2 ?? value.best_score);
  if (primary === undefined) return undefined;
  const generation = numberValue(value.generation ?? value.generation_index) ?? fallbackGeneration;
  return {
    generation,
    evaluated: numberValue(value.evaluated ?? value.evaluated_candidates) ?? 0,
    primaryMetric: primary,
    primaryLabel: textValue(value.primary_label ?? value.metric_name, "Validation score"),
    robustness: numberValue(value.robustness ?? value.best_robustness),
    diversity: numberValue(value.diversity ?? value.population_diversity),
    paretoSize: numberValue(value.pareto_size ?? value.non_dominated_count) ?? 0,
    event: textValue(value.event ?? value.message, `Generation ${generation} measured`),
  };
}

export function normalizeScientist(raw: unknown): ScientistReport | undefined {
  const envelope = object(raw);
  const value = object(envelope.proposal ?? envelope.output ?? raw);
  const experiment = object(value.proposed_experiment ?? value.experiment);
  const hypothesis = textValue(value.hypothesis);
  if (!hypothesis) return undefined;
  return {
    mode: envelope.mode === "fallback" || envelope.live === false ? "fallback" : "live",
    model: textValue(envelope.model ?? value.model, "Model not reported"),
    responseId: textValue(envelope.response_id ?? value.response_id, "Response ID not reported"),
    hypothesis,
    evidence: Array.isArray(value.evidence_used) ? value.evidence_used.map(String) : [],
    uncertainty: textValue(value.uncertainty, "Not reported"),
    experimentType: textValue(experiment.experiment_type ?? experiment.type),
    parameters: object(experiment.parameters) as Record<string, string | number>,
    control: textValue(experiment.control),
    expected: textValue(experiment.expected_observation),
    falsification: textValue(experiment.falsification_condition),
    stopCondition: textValue(experiment.stop_condition),
    cautions: Array.isArray(value.cautions) ? value.cautions.map(String) : [],
    approved: Boolean(envelope.approved ?? value.approved),
    executed: Boolean(envelope.executed ?? value.executed),
    measuredResult: summarizeMeasuredResult(envelope.result ?? value.measured_result),
    interpretation: textValue(envelope.interpretation ?? value.interpretation) || undefined,
  };
}

function summarizeMeasuredResult(raw: unknown): string | undefined {
  if (typeof raw === "string") return raw || undefined;
  const value = object(raw);
  if (Object.keys(value).length === 0) return undefined;
  const type = textValue(value.experiment_type, "Controlled experiment").replaceAll("_", " ");
  const metric = textValue(value.primary_metric);
  const control = numberValue(value.control);
  const measurements = Array.isArray(value.measurements) ? value.measurements.length : 0;
  return `${type} completed${metric ? ` · ${metric}` : ""}${control !== undefined ? ` control ${control.toFixed(3)}` : ""}${measurements ? ` · ${measurements} measured conditions` : ""}.`;
}

function numeric2D(value: unknown): number[][] | undefined {
  if (!Array.isArray(value) || !value.every((row) => Array.isArray(row))) return undefined;
  return value as number[][];
}

function numeric3D(value: unknown): number[][][] | undefined {
  if (!Array.isArray(value) || !value.every((row) => Array.isArray(row))) return undefined;
  return value as number[][][];
}

export function normalizeSpatial(raw: unknown): SpatialArtifact {
  const value = object(raw);
  const ablations = Array.isArray(value.channel_ablation) ? value.channel_ablation : [];
  return {
    rgbUrl: textValue(value.rgb_url ?? value.rgb) || undefined,
    evolvedUrl: textValue(value.evolved_url ?? value.evolved) || undefined,
    targetUrl: textValue(value.target_url ?? value.target) || undefined,
    predictionUrl: textValue(value.prediction_url) || undefined,
    errorUrl: textValue(value.error_url) || undefined,
    referenceRendering: numeric3D(value.reference_rendering),
    evolvedFalseColor: numeric3D(value.evolens_false_color),
    groundTruth: numeric2D(value.ground_truth),
    prediction: numeric2D(value.prediction),
    error: numeric2D(value.absolute_error ?? value.error_mask),
    referenceLabel: textValue(value.reference_label) || undefined,
    falseColorNotice: textValue(value.false_color_notice) || undefined,
    channelAblation: ablations.map((item, index) => {
      const entry = object(item);
      return {
        channelIndex: numberValue(entry.channel_index) ?? index,
        prediction: numeric2D(entry.prediction),
        error: numeric2D(entry.absolute_error ?? entry.error_mask),
      };
    }),
  };
}

export function normalizeDeployment(raw: unknown): DeploymentProfile | undefined {
  const value = object(raw);
  const channelCount = numberValue(value.channel_count);
  const modelSize = numberValue(value.serialized_model_size_bytes);
  const median = numberValue(value.median_inference_latency);
  const p95 = numberValue(value.p95_inference_latency);
  if (channelCount === undefined || modelSize === undefined || median === undefined || p95 === undefined) return undefined;
  return {
    taskType: value.task_type === "classification" ? "classification" : "regression",
    channelCount,
    estimatorType: textValue(value.estimator_type, "Not reported"),
    serializedModelSizeBytes: modelSize,
    measuredBatchSize: numberValue(value.measured_batch_size) ?? 0,
    measuredHostCpu: textValue(value.measured_host_cpu, "Not reported"),
    medianInferenceLatency: median,
    p95InferenceLatency: p95,
    latencyUnit: textValue(value.latency_unit, "milliseconds"),
    preprocessingMedianLatency: numberValue(value.preprocessing_median_latency) ?? 0,
    estimatedRuntimeMemoryBytes: numberValue(value.estimated_runtime_memory_bytes) ?? 0,
    quantizationStatus: textValue(value.quantization_status, "Not reported"),
    portabilityStatus: textValue(value.portability_status, "Not reported"),
    benchmarkNotice: textValue(value.benchmark_notice, "Local benchmark, not a guarantee for embedded hardware"),
  };
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(), 15_000);
  try {
    const execute = () => fetch(`${API_URL}${path}`, {
      ...init,
      signal: controller.signal,
      headers: { "Content-Type": "application/json", ...init?.headers },
    });
    let response: Response;
    try {
      response = await execute();
    } catch (caught) {
      const method = (init?.method ?? "GET").toUpperCase();
      if (method !== "GET" || controller.signal.aborted) throw caught;
      await new Promise((resolve) => window.setTimeout(resolve, 150));
      response = await execute();
    }
    if (!response.ok) {
      const detail = await response.text();
      throw new Error(detail || `Request failed (${response.status})`);
    }
    return (await response.json()) as T;
  } finally {
    window.clearTimeout(timeout);
  }
}

async function uploadRequest<T>(path: string, body: FormData): Promise<T> {
  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(), 60_000);
  try {
    const response = await fetch(`${API_URL}${path}`, {
      method: "POST",
      body,
      signal: controller.signal,
    });
    if (!response.ok) {
      const detail = await response.text();
      throw new Error(detail || `Upload failed (${response.status})`);
    }
    return (await response.json()) as T;
  } finally {
    window.clearTimeout(timeout);
  }
}

export type ReferencePayload = {
  dataset: DatasetSummary;
  config?: EvolutionConfig;
  runId?: string;
  candidates: Candidate[];
  baselines: Baseline[];
  generations: Generation[];
  spatial: SpatialArtifact;
  deployment?: DeploymentProfile;
  scientist?: ScientistReport;
  artifactLabel?: string;
};

export type ReferenceComparison = {
  dataset: DatasetSummary;
  candidate: Candidate;
  artifactSha256: string;
};

export const api = {
  async health() {
    return request<JsonObject>("/health");
  },

  async listDatasets() {
    return request<unknown[]>("/datasets");
  },

  async compareReferences(): Promise<ReferenceComparison[]> {
    const raw = await request<JsonObject>("/references/comparison");
    const items = Array.isArray(raw.items) ? raw.items : [];
    return items.flatMap((item, index) => {
      const value = object(item);
      const dataset = normalizeDataset(value.dataset, `reference-${index + 1}`);
      const candidate = normalizeCandidate(value.candidate, index, dataset.task);
      return candidate ? [{
        dataset,
        candidate,
        artifactSha256: textValue(value.artifact_sha256, "Not reported"),
      }] : [];
    });
  },

  async uploadDataset(
    file: File,
    columns: {
      target: string;
      group?: string;
      sampleId?: string;
      taskType: "auto" | "classification" | "regression";
      splitStrategy: "auto" | "group_stratified" | "random";
    },
  ) {
    const body = new FormData();
    body.append("file", file);
    body.append("target_column", columns.target);
    if (columns.group) body.append("group_column", columns.group);
    if (columns.sampleId) body.append("sample_id_column", columns.sampleId);
    body.append("task_type", columns.taskType);
    body.append("split_strategy", columns.splitStrategy);
    const raw = await uploadRequest<JsonObject>("/datasets/upload", body);
    return normalizeDataset(raw, "uploaded-dataset");
  },

  async initializeReference(datasetId: string): Promise<ReferencePayload> {
    const raw = await request<JsonObject>("/references/initialize", {
      method: "POST",
      body: JSON.stringify({ dataset_id: datasetId }),
    });
    const dataset = normalizeDataset(raw.dataset, datasetId);
    const task = dataset.task;
    const run = object(raw.run);
    const configuration = object(raw.configuration);
    const candidatesRaw = Array.isArray(raw.candidates) ? raw.candidates : [];
    const baselinesRaw = Array.isArray(raw.baselines) ? raw.baselines : [];
    const generationsRaw = Array.isArray(run.generations)
      ? run.generations
      : Array.isArray(raw.generations)
        ? raw.generations
        : [];
    return {
      dataset,
      config: Object.keys(configuration).length ? configuration as EvolutionConfig : undefined,
      runId: textValue(run.id ?? run.run_id ?? raw.run_id) || undefined,
      candidates: candidatesRaw
        .map((candidate, index) => normalizeCandidate(candidate, index, task))
        .filter((candidate): candidate is Candidate => Boolean(candidate)),
      baselines: baselinesRaw
        .map((baseline) => normalizeBaseline(baseline, task))
        .filter((baseline): baseline is Baseline => Boolean(baseline)),
      generations: generationsRaw
        .map((generation, index) => normalizeGeneration(generation, index))
        .filter((generation): generation is Generation => Boolean(generation)),
      spatial: normalizeSpatial(raw.spatial),
      deployment: normalizeDeployment(raw.deployment_profile),
      scientist: normalizeScientist(raw.scientist),
      artifactLabel: textValue(raw.artifact_label ?? run.artifact_label) || undefined,
    };
  },

  async createRun(datasetId: string, config: EvolutionConfig) {
    return request<JsonObject>("/runs", {
      method: "POST",
      body: JSON.stringify({ dataset_id: datasetId, config }),
    });
  },

  async startRun(runId: string) {
    return request<JsonObject>(`/runs/${encodeURIComponent(runId)}/start`, { method: "POST" });
  },

  async cancelRun(runId: string) {
    return request<JsonObject>(`/runs/${encodeURIComponent(runId)}/cancel`, { method: "POST" });
  },

  async getRun(runId: string) {
    return request<JsonObject>(`/runs/${encodeURIComponent(runId)}`);
  },

  async runRobustness(runId: string, body: JsonObject) {
    return request<JsonObject>(`/runs/${encodeURIComponent(runId)}/robustness`, {
      method: "POST",
      body: JSON.stringify(body),
    });
  },

  async propose(runId: string, evidence: JsonObject) {
    return request<JsonObject>("/scientist/proposals", {
      method: "POST",
      body: JSON.stringify({ run_id: runId, evidence }),
    });
  },

  async approveProposal(proposalId: string) {
    return request<JsonObject>(`/scientist/proposals/${encodeURIComponent(proposalId)}/approve`, { method: "POST" });
  },

  async executeProposal(proposalId: string) {
    return request<JsonObject>(`/scientist/proposals/${encodeURIComponent(proposalId)}/execute`, { method: "POST" });
  },

  async createExport(runId: string) {
    return request<JsonObject>(`/runs/${encodeURIComponent(runId)}/export`, { method: "POST" });
  },
};

export const getString = textValue;
export const getNumber = numberValue;
export const getObject = object;
