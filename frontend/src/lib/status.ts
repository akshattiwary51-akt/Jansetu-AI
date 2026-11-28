const STATUS: Record<string, string> = {
  DRAFT: "Draft",
  SUBMITTED: "Submitted",
  AI_VERIFICATION: "Automated pre-check",
  OFFICER_REVIEW: "With an officer",
  CORRECTION_REQUIRED: "Correction needed",
  RESUBMITTED: "Resubmitted",
  APPROVED: "Approved",
  REJECTED: "Rejected",
  COMPLETED: "Completed",
};

export const statusLabel = (status: string) => STATUS[status] ?? status;
export const IN_PROGRESS = ["SUBMITTED", "RESUBMITTED", "AI_VERIFICATION"];
