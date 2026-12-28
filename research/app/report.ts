import raw from "./generated/review.json";
import { contract } from "./contract";

// One boundary for the web app and API. Replace the snapshot reader here once ingestion exists.
export const report = contract.parse(raw);
