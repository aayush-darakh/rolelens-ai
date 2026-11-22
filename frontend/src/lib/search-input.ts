import type { SearchInput } from "@/types/career";

export const searchLimits = { query: 500, minimum: 1, maximum: 20, default: 5 };

type ParsedSearch = { input: SearchInput } | { message: string };

export function parseSearchInput(value: unknown): ParsedSearch {
  if (typeof value !== "object" || value === null || Array.isArray(value)) {
    return { message: "Send a search query as a JSON object." };
  }
  const input = value as Record<string, unknown>;
  if (Object.keys(input).some((key) => !["query", "limit", "include_exclusions"].includes(key))) {
    return { message: "Search accepts only a query, result limit, and exclusion option." };
  }
  const query = typeof input.query === "string" ? input.query.trim() : "";
  if (!query || [...query].length > searchLimits.query || query.includes("\0") || /[\uD800-\uDFFF]/u.test(query)) {
    return { message: "Enter a valid job-search query between 1 and 500 characters." };
  }
  const limit = input.limit === undefined ? searchLimits.default : input.limit;
  if (typeof limit !== "number" || !Number.isInteger(limit) || limit < searchLimits.minimum || limit > searchLimits.maximum) {
    return { message: "Choose a whole-number result limit from 1 to 20." };
  }
  const includeExclusions = input.include_exclusions === undefined ? false : input.include_exclusions;
  if (typeof includeExclusions !== "boolean") {
    return { message: "Choose whether to include exclusion examples." };
  }
  return { input: { query, limit, include_exclusions: includeExclusions } };
}
