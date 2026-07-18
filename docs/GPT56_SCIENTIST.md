# GPT-5.6 Scientist

EvoLens uses the OpenAI Responses API with the explicit configurable default model
`gpt-5.6-sol`. Structured outputs define onboarding and controlled-experiment proposals.
Reasoning effort is set intentionally per call: the tiny connection test uses `none`, while
onboarding uses `low` under a bounded token budget. See the official
[model guidance](https://developers.openai.com/api/docs/guides/model-guidance?model=gpt-5.6).

## Modes

- **Live ready:** `OPENAI_API_KEY` exists only in the API environment. The UI can run a
  small connection test and displays the actual returned model, response ID, and token use.
- **Offline sample:** no key exists. The UI and API use unmistakable offline labels; no
  fabricated response ID or live cost is shown.

The key is never returned to the frontend. Add it to ignored `.env`, restart the local
services, and use Settings to test one small request.

## Cost controls

Per-project call count, maximum input/output tokens, optional spend cap, and follow-up
approval are explicit environment settings. Estimated cost appears only when current
per-million-token rates are supplied by the user. EvoLens deliberately does not embed or
invent pricing.

## Evidence boundary

The established measured-run scientist receives compact aggregate evidence, never raw
spectra, target rows, coordinates, identifiers, or held-out records. Private uploads need
separate consent before even compact summaries are eligible. Requests persist a purpose,
model, response ID, token use, optional cost, and evidence hash.

GPT output is always a proposal. It cannot write metrics, open the test split, fetch data,
change licensing, execute shell/source code, or deploy a design. Deterministic EvoLens code
validates an allowlisted experiment and computes its measurement after user approval.

## Guided onboarding

Onboarding converts a goal into a structured draft covering task, target, expected data,
required ground truth, geometry, confounders, wavelength needs, deployment requirements,
validation plan, risks, data recommendations, and feasibility warning. The schema requires
`requires_user_approval: true`.

The draft can be useful even when it concludes that the goal needs clarification. It is not
evidence that a target is spectrally detectable or that a suitable dataset exists.
