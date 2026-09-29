import { ApiError } from "./api";

export function describeError(error: unknown): string {
  if (error instanceof ApiError) {
    const detail = error.detail;
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail)) {
      const messages = detail.flatMap((issue) => {
        if (issue && typeof issue === "object" && "msg" in issue && typeof issue.msg === "string") {
          return [issue.msg];
        }
        return [];
      });
      if (messages.some((message) => message.toLowerCase().includes("opening balances must satisfy"))) {
        return "These starting balances don't add up. The business's assets must equal its loans and bills owed, plus owner equity. Check the amounts, or leave Owner equity blank to calculate it automatically.";
      }
      return "Some information is missing or invalid. Review your entries and try again.";
    }
    if (detail && typeof detail === "object") {
      if ("errors" in detail && Array.isArray(detail.errors)) {
        return detail.errors.map(String).join(" ");
      }
      if ("row_errors" in detail && Array.isArray(detail.row_errors)) {
        return detail.row_errors
          .map((row) => {
            if (!row || typeof row !== "object" || !("row" in row)) return String(row);
            const messages = "errors" in row && Array.isArray(row.errors) ? row.errors.join(" ") : "Invalid row";
            return `Row ${row.row}: ${messages}`;
          })
          .join(" ");
      }
    }
    return error.message || `Request failed (${error.status})`;
  }
  return error instanceof Error ? error.message : "Something went wrong. Please try again.";
}