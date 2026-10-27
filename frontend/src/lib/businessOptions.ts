// Choices shared by sign-up and the business profile editor.

export const INDUSTRIES = [
  "Retail",
  "Wholesale and distribution",
  "Food and beverage",
  "Manufacturing",
  "Agriculture",
  "Construction",
  "Transport and logistics",
  "Hospitality and tourism",
  "Professional services",
  "Personal services",
  "Healthcare",
  "Education",
  "Other",
];

export const PROVINCES = [
  "Phnom Penh",
  "Banteay Meanchey",
  "Battambang",
  "Kampong Cham",
  "Kampong Chhnang",
  "Kampong Speu",
  "Kampong Thom",
  "Kampot",
  "Kandal",
  "Kep",
  "Koh Kong",
  "Kratié",
  "Mondulkiri",
  "Oddar Meanchey",
  "Pailin",
  "Preah Sihanouk",
  "Preah Vihear",
  "Prey Veng",
  "Pursat",
  "Ratanakiri",
  "Siem Reap",
  "Stung Treng",
  "Svay Rieng",
  "Takeo",
  "Tbong Khmum",
];

const JUMP_KEY = "finext.jumpToMonth";

/** Remember a month (YYYY-MM) for the next page to open on. */
export function setJumpMonth(month: string) {
  try {
    sessionStorage.setItem(JUMP_KEY, month);
  } catch {
    // Without storage the next page simply opens on its usual month.
  }
}

// React may run a state initialiser twice in development, so a month just taken is
// still returned for a moment afterwards.
let lastTaken: { month: string; at: number } | null = null;

/** Read and clear the month handed over by another page, if any. */
export function takeJumpMonth(): string | null {
  if (lastTaken && Date.now() - lastTaken.at < 1000) return lastTaken.month;
  try {
    const month = sessionStorage.getItem(JUMP_KEY);
    sessionStorage.removeItem(JUMP_KEY);
    lastTaken = month ? { month, at: Date.now() } : null;
    return month;
  } catch {
    return null;
  }
}
