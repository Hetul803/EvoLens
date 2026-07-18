# Edge and IoT roadmap

## From virtual sensor to deployable system

EvoLens currently optimizes sampled Gaussian response functions against historical
spectral data. A candidate genome is an evidence-backed design input, not a bill of
materials, optical stack, embedded model, or certified device. Moving to edge/IoT use
requires a gated hardware–software program.

```mermaid
flowchart LR
    A["Virtual candidate"] --> B["Optical feasibility review"]
    B --> C["Tolerance + detector simulation"]
    C --> D["Bench prototype"]
    D --> E["Calibration transfer"]
    E --> F["Embedded inference profile"]
    F --> G["Field validation"]
    G --> H["Monitored deployment"]
```

Failure at any gate returns evidence to a new versioned EvoLens experiment. Software
optimization alone cannot skip a gate.

## Readiness grades

Dataset manifests use a data-to-hardware evidence grade, not a device certification:

| Grade | Meaning |
| --- | --- |
| D | Band-index-only benchmark; no verified wavelength transfer. |
| C | Approximate spectral coordinates; exploratory channel regions only. |
| B | Verified sensor calibration path, but significant platform/scene transfer remains. |
| A | Exact spectral grid and documented laboratory measurement context; hardware response still unvalidated. |

HYPSO-1 is registered as B and the ICRAF–ISRIC VisNIR lane as A. Neither grade claims a
fabricated channel, detector compatibility, or field readiness.

## Deployment-relevant objectives

The current export includes a measured `DeploymentProfile`: task and channel count,
preprocessing steps, estimator type, in-memory joblib serialization size, batch size,
current host CPU, median/p95 model-prediction latency, median/p95 Gaussian-integration
latency, and an estimate based on the actual model and measured arrays. The fitted joblib
payload is measured but deliberately not exported because loading executable pickle-family
artifacts is unsafe outside a trusted environment. Peak process memory, quantization,
target-device latency, energy, and deadline behavior remain unmeasured.

Every profile says **Local benchmark, not a guarantee for embedded hardware**.

Future optimization can add measured or explicitly modeled objectives:

- acquisition time and exposure budget;
- ADC bit depth and quantization error;
- detector/filter quantum efficiency and out-of-band rejection;
- channel switching or simultaneous-channel constraints;
- estimator memory, multiply-accumulate count, latency, and energy;
- uplink/storage reduction;
- calibration drift across temperature and aging;
- missing-channel safe behavior and confidence calibration.

Until a value comes from a named hardware profile, it must be labeled a proxy. EvoLens
must not turn an assumed bandwidth/energy formula into a measured IoT saving.

## HYPSO-1 path: on-board classification

The sea/land/cloud task illustrates a possible edge filter that could prioritize or mask
data products before transfer. The roadmap is:

1. validate scene-held-out behavior across more labeled captures, seasons, geography, and
   radiometric conditions;
2. map virtual response curves to an actual optical/filter/detector concept;
3. simulate instrument response and calibration uncertainty rather than only generic
   Gaussian perturbations;
4. train a compact classifier using measurements from the proposed channels;
5. benchmark latency, memory, energy, and numeric precision on the target SoC;
6. compare failure costs for confusing cloud, saturated pixels, land, and water;
7. run shadow-mode inference on new captures before enabling operational decisions.

Do not imply that EvoLens modifies or has flown on HYPSO-1.

## OSSL path: field or benchtop soil sensing

The organic-carbon regression lane illustrates a smaller spectrometer/filter concept for
soil screening. The roadmap is:

1. define sample preparation, moisture, particle-size, illumination, geometry, reference,
   and temperature protocols;
2. acquire paired full-spectrum and prototype-channel measurements on independent samples;
3. measure filter/detector response and transfer it into calibration rather than assuming
   ideal Gaussians;
4. perform site/geography/instrument external validation and report representativeness;
5. quantify uncertainty and specify when the device must abstain or request laboratory
   analysis;
6. validate maintenance, reference-standard, drift-check, and recalibration schedules.

The OSSL result alone is not a soil diagnostic or regulatory measurement.

## Proposed runtime architecture

An eventual deployment package should contain a signed sensor/model manifest, response
calibration version, preprocessing graph, compact model, class/target units, uncertainty
policy, supported hardware profile, and known-distribution envelope. The device should
emit:

- pseudonymous device and firmware versions;
- sensor/calibration/model manifest hashes;
- channel health and saturation flags;
- prediction plus uncertainty/abstention status;
- monotonic timestamp and local run ID;
- no raw spectral payload by default unless policy explicitly permits it.

Cloud services would manage signed updates, fleet health, drift aggregates, and explicit
data-upload policies. They must not silently replace a model or calibration while keeping
the same version label.

## Security and safety gates

- Secure boot, signed firmware/model bundles, rollback protection, and least-privilege
  credentials.
- Encrypted transport and device-specific identity; no shared fleet secret.
- Offline-safe behavior, bounded queues, and a documented response to missing channels or
  failed calibration.
- Threat modeling for poisoned updates, sensor spoofing, data exfiltration, replay, and
  unauthorized remote experiment execution.
- Auditability from field prediction back to firmware, calibration, candidate genome,
  training run, prepared dataset, and source rights.
- Human review for domain consequences; the GPT scientist never directly deploys a change.

## Milestones

1. **Signed profile evolution:** extend the current measured local profile into a signed,
   target-specific deployment specification with golden test vectors.
2. **Hardware-in-the-loop:** measured response curves and target-board estimator benchmark.
3. **Calibration transfer:** paired reference/prototype data with uncertainty propagation.
4. **Shadow pilot:** versioned field telemetry with no autonomous downstream action.
5. **External validation:** new sites/instruments/conditions and predefined acceptance
   criteria.
6. **Controlled release:** signed update, rollback, monitoring, support, and incident plan.

Each milestone should add measured evidence to a new run lineage. None is claimed complete
by the current prototype.

## Complete-lab compute path

The expanded Model Lab is CPU-first and records its actual training device. PyTorch can use
Apple Silicon MPS or CUDA only when explicitly selected and available. Accelerator success
is a local software measurement, not evidence of target-board compatibility. Before edge
deployment, export a non-pickle runtime graph, measure numeric parity/quantization,
benchmark latency and peak memory on the actual target, and validate abstention and
calibration under hardware-in-the-loop spectral response.
