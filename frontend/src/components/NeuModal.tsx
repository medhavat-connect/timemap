import type { ReactNode } from "react";
import { X } from "lucide-react";

interface NeuModalProps {
  open: boolean;
  onClose: () => void;
  title: string;
  subtitle?: string;
  variant?: "modal" | "drawer";
  children: ReactNode;
}

export function NeuModal({
  open,
  onClose,
  title,
  subtitle,
  variant = "modal",
  children,
}: NeuModalProps) {
  if (!open) return null;

  if (variant === "drawer") {
    return (
      <div
        className="fixed inset-0 z-50 flex justify-end bg-[#0B132B]/35 backdrop-blur-[2px]"
        onClick={onClose}
      >
        <div
          className="h-full w-full max-w-lg overflow-y-auto bg-[#F4F6FA] p-6 shadow-[-12px_0_32px_rgba(11,19,43,0.20)]"
          onClick={(e) => e.stopPropagation()}
        >
          <div className="mb-5 flex items-start justify-between gap-4 border-b border-[#1B3863]/10 pb-4">
            <div>
              <h2 className="text-lg font-bold text-[#0B132B]">{title}</h2>
              {subtitle && <p className="mt-0.5 text-xs text-[#0B132B]/60">{subtitle}</p>}
            </div>
            <button
              type="button"
              onClick={onClose}
              aria-label="Close drawer"
              className="neu-btn flex h-9 w-9 items-center justify-center text-[#0B132B]"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
          {children}
        </div>
      </div>
    );
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-[#0B132B]/35 p-4 backdrop-blur-[2px]"
      onClick={onClose}
    >
      <div
        className="neu-card max-h-[90vh] w-full max-w-lg overflow-y-auto p-6"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="mb-5 flex items-start justify-between gap-4 border-b border-[#1B3863]/10 pb-4">
          <div>
            <h2 className="text-lg font-bold text-[#0B132B]">{title}</h2>
            {subtitle && <p className="mt-0.5 text-xs text-[#0B132B]/60">{subtitle}</p>}
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close modal"
            className="neu-btn flex h-9 w-9 items-center justify-center text-[#0B132B]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
        {children}
      </div>
    </div>
  );
}
