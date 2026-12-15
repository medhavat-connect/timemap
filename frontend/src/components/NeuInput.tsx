import type {
  InputHTMLAttributes,
  SelectHTMLAttributes,
  TextareaHTMLAttributes,
} from "react";

interface BaseFieldProps {
  label?: string;
  error?: string;
  hint?: string;
}

export function NeuInput({
  label,
  error,
  hint,
  className = "",
  id,
  ...rest
}: BaseFieldProps & InputHTMLAttributes<HTMLInputElement>) {
  const inputId = id ?? (label ? `input-${label.toLowerCase().replace(/\s+/g, "-")}` : undefined);
  return (
    <div className="flex flex-col gap-1.5">
      {label && (
        <label htmlFor={inputId} className="text-xs font-semibold text-[#0B132B]/75">
          {label}
        </label>
      )}
      <input
        id={inputId}
        className={`neu-inset w-full px-3.5 py-2.5 text-sm text-[#0B132B] placeholder:text-[#0B132B]/40 ${
          error ? "border-[#991B1B]" : ""
        } ${className}`}
        {...rest}
      />
      {error ? (
        <p className="text-xs font-medium text-[#991B1B]">{error}</p>
      ) : hint ? (
        <p className="text-xs text-[#0B132B]/55">{hint}</p>
      ) : null}
    </div>
  );
}

export function NeuSelect({
  label,
  error,
  hint,
  className = "",
  id,
  children,
  ...rest
}: BaseFieldProps & SelectHTMLAttributes<HTMLSelectElement>) {
  const selectId = id ?? (label ? `select-${label.toLowerCase().replace(/\s+/g, "-")}` : undefined);
  return (
    <div className="flex flex-col gap-1.5">
      {label && (
        <label htmlFor={selectId} className="text-xs font-semibold text-[#0B132B]/75">
          {label}
        </label>
      )}
      <select
        id={selectId}
        className={`neu-inset w-full px-3.5 py-2.5 text-sm text-[#0B132B] ${
          error ? "border-[#991B1B]" : ""
        } ${className}`}
        {...rest}
      >
        {children}
      </select>
      {error ? (
        <p className="text-xs font-medium text-[#991B1B]">{error}</p>
      ) : hint ? (
        <p className="text-xs text-[#0B132B]/55">{hint}</p>
      ) : null}
    </div>
  );
}

export function NeuTextarea({
  label,
  error,
  hint,
  className = "",
  id,
  ...rest
}: BaseFieldProps & TextareaHTMLAttributes<HTMLTextAreaElement>) {
  const areaId = id ?? (label ? `textarea-${label.toLowerCase().replace(/\s+/g, "-")}` : undefined);
  return (
    <div className="flex flex-col gap-1.5">
      {label && (
        <label htmlFor={areaId} className="text-xs font-semibold text-[#0B132B]/75">
          {label}
        </label>
      )}
      <textarea
        id={areaId}
        className={`neu-inset w-full px-3.5 py-2.5 text-sm text-[#0B132B] placeholder:text-[#0B132B]/40 ${
          error ? "border-[#991B1B]" : ""
        } ${className}`}
        {...rest}
      />
      {error ? (
        <p className="text-xs font-medium text-[#991B1B]">{error}</p>
      ) : hint ? (
        <p className="text-xs text-[#0B132B]/55">{hint}</p>
      ) : null}
    </div>
  );
}
