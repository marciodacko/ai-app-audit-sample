import type { ButtonHTMLAttributes, InputHTMLAttributes, ReactNode, TextareaHTMLAttributes } from "react";
import { statusLabel } from "../lib/format";

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "outline" | "danger" | "link";
  size?: "md" | "sm";
};

export function Button({ variant = "primary", size = "md", className = "", type = "button", ...props }: ButtonProps) {
  if (variant === "link") {
    return (
      <button
        type={type}
        {...props}
        className={`font-semibold text-pen underline decoration-1 underline-offset-4 hover:decoration-2 disabled:opacity-50 ${className}`}
      />
    );
  }
  const tone = {
    primary: "border border-pen bg-pen text-white hover:border-pen-dark hover:bg-pen-dark",
    outline: "border border-rule-strong bg-paper text-ink hover:border-ink",
    danger: "border border-rule-strong bg-paper text-redpen hover:border-redpen hover:bg-redpen-soft",
  }[variant];
  const scale = size === "sm" ? "px-2.5 py-1 text-sm" : "px-4 py-2.5 text-[0.95rem]";
  return (
    <button
      type={type}
      {...props}
      className={`inline-flex items-center justify-center rounded-md font-semibold whitespace-nowrap disabled:cursor-not-allowed disabled:opacity-50 ${tone} ${scale} ${className}`}
    />
  );
}

const inputClass =
  "w-full rounded-md border border-rule-strong bg-paper px-3 py-2 text-ink placeholder:text-ink-soft/70 focus:border-pen focus:outline-2 focus:outline-offset-0 focus:outline-pen/25";

export function Field({ label, hint, ...props }: InputHTMLAttributes<HTMLInputElement> & { label: string; hint?: string }) {
  return (
    <label className="block">
      <span className="mb-1.5 block text-sm font-semibold">{label}</span>
      <input {...props} className={inputClass} />
      {hint && <span className="mt-1.5 block text-sm text-ink-soft">{hint}</span>}
    </label>
  );
}

export function TextArea({
  label,
  ...props
}: TextareaHTMLAttributes<HTMLTextAreaElement> & { label: string }) {
  return (
    <label className="block">
      <span className="mb-1.5 block text-sm font-semibold">{label}</span>
      <textarea {...props} className={inputClass} />
    </label>
  );
}

/** Highlighter: for the one thing on the line that needs attention. */
export function Mark({ children }: { children: ReactNode }) {
  return <span className="bg-marker box-decoration-clone px-1 font-semibold">{children}</span>;
}

/** Booking status as it would be written in the book: crossed out, in red pen, or plain. */
export function StatusText({ status }: { status: string }) {
  const tone =
    status === "no_show" ? "font-semibold text-redpen" : status === "confirmed" ? "font-semibold" : "text-ink-soft";
  return <span className={tone}>{statusLabel(status)}</span>;
}

export function PageTitle({ title, subtitle, aside }: { title: string; subtitle?: string; aside?: ReactNode }) {
  return (
    <div className="mb-8 flex flex-wrap items-end justify-between gap-x-6 gap-y-3">
      <div>
        <h1 className="text-4xl leading-tight font-extrabold tracking-tight">{title}</h1>
        {subtitle && <p className="mt-1.5 text-ink-soft">{subtitle}</p>}
      </div>
      {aside}
    </div>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <p className="border-t-2 border-ink pt-4 text-ink-soft">{children}</p>;
}
