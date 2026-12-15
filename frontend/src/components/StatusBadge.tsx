interface StatusBadgeProps {
  status: string;
  className?: string;
}

const STATUS_STYLE_MAP: Record<string, { bg: string; text: string; label: string }> = {
  APPROVED: { bg: "bg-[#DCFCE7]", text: "text-[#166534]", label: "Approved" },
  ACTIVE: { bg: "bg-[#DCFCE7]", text: "text-[#166534]", label: "Active" },
  PENDING: { bg: "bg-[#FEF3C7]", text: "text-[#92400E]", label: "Pending" },
  GRACE: { bg: "bg-[#FEF3C7]", text: "text-[#92400E]", label: "Grace Period" },
  REJECTED: { bg: "bg-[#FEE2E2]", text: "text-[#991B1B]", label: "Rejected" },
  EXPIRED: { bg: "bg-[#FEE2E2]", text: "text-[#991B1B]", label: "Expired" },
  CANCELLED: { bg: "bg-[#FEE2E2]", text: "text-[#991B1B]", label: "Cancelled" },
  ARCHIVED: { bg: "bg-[#E2E8F0]", text: "text-[#475569]", label: "Archived" },
  ADJUSTMENT_REQUESTED: {
    bg: "bg-[#EDE9FE]",
    text: "text-[#4A3AFF]",
    label: "Adjustment Requested",
  },
  DRAFT: { bg: "bg-[#EEF1F7]", text: "text-[#1B3863]", label: "Draft" },
};

export function StatusBadge({ status, className = "" }: StatusBadgeProps) {
  const key = status.toUpperCase();
  const cfg = STATUS_STYLE_MAP[key] ?? {
    bg: "bg-[#EEF1F7]",
    text: "text-[#1B3863]",
    label: status,
  };

  return (
    <span
      className={`inline-flex items-center rounded-full border border-[#1B3863]/12 px-2.5 py-0.5 text-xs font-semibold ${cfg.bg} ${cfg.text} ${className}`}
    >
      {cfg.label}
    </span>
  );
}
