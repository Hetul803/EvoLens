export const DEPLOYMENT_MODE =
  process.env.NEXT_PUBLIC_DEPLOYMENT_MODE === "hosted_reference"
    ? "hosted_reference"
    : "local_full";

export const HOSTED_REFERENCE = DEPLOYMENT_MODE === "hosted_reference";
export const DEFAULT_REFERENCE_PATH = "/references/hypso1-sea-land-cloud";
