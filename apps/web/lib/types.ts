export type Channel = {
  id: string;
  center: number;
  fwhm: number;
  exposure: number;
  color: string;
  label: string;
};

export type Metrics = {
  task: "regression" | "classification";
  primaryLabel: string;
  primary: number;
  secondary: Array<{ label: string; value: number }>;
  robustness?: number;
  confusionMatrix?: number[][];
  perClass?: Array<{
    label: string;
    precision: number;
    recall: number;
    f1: number;
    support: number;
  }>;
};

export type Candidate = {
  id: string;
  rank: number;
  genomeHash: string;
  channels: Channel[];
  validation: Metrics;
  test?: Metrics;
  overlap: number;
  manufacturingPenalty: number;
  parents: string[];
  mutation: string;
};

export type Generation = {
  generation: number;
  evaluated: number;
  primaryMetric: number;
  primaryLabel: string;
  robustness?: number;
  diversity?: number;
  paretoSize: number;
  event: string;
};

export type DatasetSummary = {
  id: string;
  name: string;
  samples?: number;
  bands?: number;
  groups?: number;
  wavelengthMin?: number;
  wavelengthMax?: number;
  wavelengthVerified: boolean;
  target: string;
  kind: "public" | "uploaded";
  task: "regression" | "classification";
  provenance: string;
};

export type DatasetStory = {
  id: "hypso1" | "ossl";
  eyeName: string;
  datasetName: string;
  organization: string;
  description: string;
  task: "regression" | "classification";
  taskLabel: string;
  bands: string;
  wavelength: string;
  license: string;
  version: string;
  evidencePath: string;
  hardwareGrade: string;
  accent: "orbital" | "soil";
};

export type EvolutionConfig = {
  channelMode: "fixed" | "variable";
  channels: number;
  minChannels: number;
  maxChannels: number;
  population: number;
  generations: number;
  seed: number;
  noise: number;
  minFwhm: number;
  maxFwhm: number;
  estimator: "ridge" | "extra_trees";
};

export type Baseline = {
  name: string;
  detail: string;
  primaryLabel: string;
  primary: number;
  secondaryLabel?: string;
  secondary?: number;
  accent?: boolean;
};

export type ScientistReport = {
  mode: "fallback" | "live";
  model: string;
  responseId: string;
  hypothesis: string;
  evidence: string[];
  uncertainty: string;
  experimentType: string;
  parameters: Record<string, string | number>;
  control: string;
  expected: string;
  falsification: string;
  stopCondition: string;
  cautions: string[];
  approved: boolean;
  executed: boolean;
  measuredResult?: string;
  interpretation?: string;
};

export type RunPhase =
  | "idle"
  | "loading"
  | "ready"
  | "running"
  | "complete"
  | "error";

export type RunSource = "none" | "precomputed" | "live";

export type InstallStatus = "not-installed" | "installing" | "ready" | "error";

export type SpatialArtifact = {
  rgbUrl?: string;
  evolvedUrl?: string;
  targetUrl?: string;
  predictionUrl?: string;
  errorUrl?: string;
  referenceRendering?: number[][][];
  evolvedFalseColor?: number[][][];
  groundTruth?: number[][];
  prediction?: number[][];
  error?: number[][];
  referenceLabel?: string;
  falseColorNotice?: string;
  channelAblation?: Array<{
    channelIndex: number;
    prediction?: number[][];
    error?: number[][];
  }>;
};

export type DeploymentProfile = {
  taskType: "regression" | "classification";
  channelCount: number;
  estimatorType: string;
  serializedModelSizeBytes: number;
  measuredBatchSize: number;
  measuredHostCpu: string;
  medianInferenceLatency: number;
  p95InferenceLatency: number;
  latencyUnit: string;
  preprocessingMedianLatency: number;
  estimatedRuntimeMemoryBytes: number;
  quantizationStatus: string;
  portabilityStatus: string;
  benchmarkNotice: string;
};
