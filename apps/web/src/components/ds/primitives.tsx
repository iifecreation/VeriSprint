"use client";

import type { ButtonHTMLAttributes, HTMLAttributes } from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { Loader2 } from "lucide-react";
import { cn } from "@/lib/utils";

export const buttonVariants = cva(
  "inline-flex items-center justify-center gap-2 rounded-xl font-semibold transition-all duration-150 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#014251] disabled:pointer-events-none disabled:opacity-50 cursor-pointer",
  {
    variants: {
      variant: {
        primary: "bg-[#014251] text-white hover:bg-[#025b6f] shadow-xs",
        secondary: "bg-[var(--surface-raised)] text-[var(--foreground)] border border-[var(--line-strong)] hover:bg-white",
        outline: "bg-transparent text-[var(--foreground)] border border-[var(--line-strong)] hover:border-[#014251] hover:text-[#014251]",
        ghost: "bg-transparent text-[var(--text-muted)] hover:bg-[var(--surface-raised)] hover:text-[var(--foreground)]",
        link: "bg-transparent text-[#014251] underline-offset-4 hover:underline px-0 h-auto min-h-0",
        cta: "bg-[#014251] text-white hover:bg-[#025b6f] rounded-full shadow-md",
        icon: "bg-[var(--surface)] text-[var(--foreground)] border border-[var(--line)] p-0 w-11",
      },
      size: {
        sm: "h-10 px-3.5 text-xs",
        md: "min-h-[var(--btn-height)] px-5 text-sm",
        lg: "h-[52px] px-7 text-sm",
      },
    },
    defaultVariants: {
      variant: "primary",
      size: "md",
    },
  },
);

export interface DsButtonProps
  extends ButtonHTMLAttributes<HTMLButtonElement>,
    VariantProps<typeof buttonVariants> {
  loading?: boolean;
}

export function DsButton({ className, variant, size, loading, disabled, children, ...props }: DsButtonProps) {
  return (
    <button
      type={props.type ?? "button"}
      disabled={disabled || loading}
      className={cn(buttonVariants({ variant, size }), className)}
      {...props}
    >
      {loading && <Loader2 className="h-4 w-4 animate-spin" aria-hidden />}
      {children}
    </button>
  );
}

export function MetricValue({ value, className }: { value: string | number; className?: string }) {
  return <span className={cn("font-tabular font-bold tracking-tight text-[var(--foreground)]", className)}>{value}</span>;
}

export function DsCard({
  showcase = false,
  className,
  children,
  ...props
}: HTMLAttributes<HTMLDivElement> & { showcase?: boolean }) {
  return (
    <div
      className={cn(
        "border border-[var(--line)] bg-[var(--surface)] p-6 shadow-xs",
        showcase ? "rounded-[var(--radius-showcase)] p-7" : "rounded-[var(--radius-card)]",
        className,
      )}
      {...props}
    >
      {children}
    </div>
  );
}
