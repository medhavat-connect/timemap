import type { ButtonHTMLAttributes, ReactNode } from "react";

interface NeuButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  children: ReactNode;
  variant?: "default" | "primary" | "accent" | "danger" | "ghost";
  size?: "sm" | "md" | "lg";
  loading?: boolean;
}

const sizeClasses = {
  sm: "px-3 py-1.5 text-xs font-semibold",
  md: "px-4 py-2.5 text-sm font-semibold",
  lg: "px-6 py-3 text-sm font-semibold",
};

const variantClasses = {
  default: "neu-btn text-[#0B132B]",
  primary: "neu-btn-primary text-white",
  accent:
    "rounded-[12px] bg-[#00D2FF] text-[#0B132B] font-semibold border border-[#00B8E0] shadow-[-3px_-3px_8px_#FFFFFF,4px_4px_12px_rgba(0,210,255,0.28)] hover:brightness-105 transition-all cursor-pointer disabled:opacity-55 disabled:cursor-not-allowed",
  danger:
    "rounded-[12px] bg-[#FEE2E2] text-[#991B1B] font-semibold border border-[#FCA5A5] shadow-[-3px_-3px_8px_#FFFFFF,3px_3px_8px_rgba(153,27,27,0.12)] hover:brightness-95 transition-all cursor-pointer disabled:opacity-55 disabled:cursor-not-allowed",
  ghost:
    "rounded-[10px] text-[#1B3863] hover:bg-[#1B3863]/8 transition-colors cursor-pointer disabled:opacity-55 disabled:cursor-not-allowed",
};

export function NeuButton({
  children,
  variant = "default",
  size = "md",
  loading = false,
  disabled,
  className = "",
  type = "button",
  ...rest
}: NeuButtonProps) {
  return (
    <button
      type={type}
      disabled={disabled || loading}
      className={`inline-flex items-center justify-center gap-2 ${sizeClasses[size]} ${variantClasses[variant]} ${className}`}
      {...rest}
    >
      {loading && (
        <span className="inline-block h-3.5 w-3.5 animate-spin rounded-full border-2 border-current border-t-transparent" />
      )}
      {children}
    </button>
  );
}
