import { ApiError } from "./api";

/** Shown when starting balances fail the accounting equation check. */
export const BALANCE_ERROR =
  "What you own must equal what you owe plus the owner's share. Check the amounts, or leave Owner's money in blank and FINEXT will work it out for you.";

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
      // Backend (schemas/business.py): "opening amounts must balance: ..."; older wording kept too.
      if (messages.some((message) => /opening (amounts must balance|balances must satisfy)/i.test(message))) {
        return BALANCE_ERROR;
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