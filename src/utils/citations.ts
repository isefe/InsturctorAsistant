export function stripInlineCitations(content: string): string {
  return content
    .replace(/\s*\[(?:C\d+)\](?:\s*,\s*\[(?:C\d+)\])*/g, "")
    .replace(/\s+([,.;:!?])/g, "$1")
    .replace(/([,.;:!?])([A-Za-z0-9\u00C0-\u024F])/g, "$1 $2")
    .replace(/[ \t]+\n/g, "\n")
    .replace(/\n{3,}/g, "\n\n")
    .replace(/[ \t]{2,}/g, " ")
    .trim();
}
