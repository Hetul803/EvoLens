import type { DatasetStory, EvolutionConfig, ScientistReport } from "./types";

export const DATASET_GALLERY: DatasetStory[] = [
  {
    id: "hypso1",
    eyeName: "Orbital Eye",
    datasetName: "HYPSO-1",
    organization: "NTNU SmallSat Lab",
    description:
      "Explore a compact orbital sensor for separating sea, land, and cloud in public hyperspectral satellite imagery.",
    task: "classification",
    taskLabel: "Sea · land · cloud classification",
    bands: "120 source bands",
    wavelength: "Approx. 400–800 nm · verified at ingest",
    license: "CC BY-NC-SA 4.0 · noncommercial",
    version: "DataverseNO V1 · EvoLens manifest 1.0",
    evidencePath: "Orbital scene classification evidence",
    hardwareGrade: "Readiness grade B · virtual sensor only",
    accent: "orbital",
  },
  {
    id: "ossl",
    eyeName: "Soil Eye",
    datasetName: "OSSL",
    organization: "ICRAF · ISRIC · OSSL",
    description:
      "Evolve a task-specific spectral eye for a selected soil-property regression target across a public spectral library.",
    task: "regression",
    taskLabel: "Soil property regression",
    bands: "1,076 VisNIR bands",
    wavelength: "350–2,500 nm · exact per-band metadata",
    license: "CC BY 4.0 · selected ICRAF–ISRIC component",
    version: "OSSL v1.2 · EvoLens manifest 1.2",
    evidencePath: "Soil regression and channel-ablation evidence",
    hardwareGrade: "Readiness grade A · laboratory spectra",
    accent: "soil",
  },
];

export const DEFAULT_CONFIG: EvolutionConfig = {
  channelMode: "fixed",
  channels: 4,
  minChannels: 3,
  maxChannels: 6,
  population: 8,
  generations: 3,
  seed: 1287,
  noise: 0.01,
  minFwhm: 18,
  maxFwhm: 70,
  estimator: "extra_trees",
};

export const EMPTY_SCIENTIST: ScientistReport = {
  mode: "fallback",
  model: "Not requested",
  responseId: "Unavailable",
  hypothesis: "No proposal has been created from measured run evidence.",
  evidence: [],
  uncertainty: "Run or open a reproducible public artifact before requesting a proposal.",
  experimentType: "",
  parameters: {},
  control: "",
  expected: "",
  falsification: "",
  stopCondition: "",
  cautions: ["Model-authored hypotheses are never displayed as measured results."],
  approved: false,
  executed: false,
};
