import type { HTMLAttributes, ReactNode } from "react";

interface NeuCardProps extends HTMLAttributes<HTMLDivElement> {
  children: ReactNode;
  padding?: "none" | "sm" | "md" | "lg";
}

const paddingMap = {
  none: "",
  sm: "p-4",
  md: "p-6",
  lg: "p-8",
};

export function NeuCard({
  children,
  padding = "md",
  className = "",
  ...rest
}: NeuCardProps) {
  return (
    <div className={`neu-card ${paddingMap[padding]} ${className}`} {...rest}>
      {children}
    </div>
  );
}
