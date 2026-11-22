export function displayCategory(value: string): string {
  const labels: Record<string, string> = {
    onsite: "On-site", remote: "Remote", hybrid: "Hybrid",
    internship: "Internship", "full-time": "Full-time", contract: "Contract",
  };
  return labels[value] ?? value;
}
