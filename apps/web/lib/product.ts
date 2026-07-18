import product from "../../../config/product.json";

export const PRODUCT = {
  ...product,
  version: "Prototype 0.1",
} as const;

export const SCIENCE_NOTICE =
  "Candidate virtual sensor · Physical validation and optical-engineering review required";
