import { cva, type VariantProps } from "class-variance-authority";
import { clsx, type ClassValue } from "clsx";
import { forwardRef, useId, type ComponentProps, type ReactNode } from "react";
import { twMerge } from "tailwind-merge";

export const cn = (...c: ClassValue[]) => twMerge(clsx(c));

export const buttonStyles = cva(
  "inline-flex items-center justify-center rounded-md px-4 py-2 text-sm font-semibold " +
    "transition-colors disabled:opacity-50 disabled:pointer-events-none",
  {
    variants: {
      variant: {
        primary: "bg-navy-900 text-white hover:bg-navy-700",
        accent: "bg-saffron-500 text-navy-900 hover:brightness-95",
        outline: "border border-slate-300 bg-white hover:bg-slate-50",
      },
    },
    defaultVariants: { variant: "primary" },
  },
);

export function Button({ className, variant, ...props }:
  ComponentProps<"button"> & VariantProps<typeof buttonStyles>) {
  return <button className={cn(buttonStyles({ variant }), className)} {...props} />;
}

export const Card = ({ className, ...props }: ComponentProps<"div">) => (
  <div className={cn("rounded-lg border border-slate-200 bg-white p-5", className)} {...props} />
);

export const Field = forwardRef<HTMLInputElement,
  ComponentProps<"input"> & { label: string; error?: string }>(
  ({ label, error, className, ...props }, ref) => {
    const id = useId();
    return (
      <div className="space-y-1">
        <label htmlFor={id} className="block text-sm font-medium">{label}</label>
        <input id={id} ref={ref} aria-invalid={!!error}
          aria-describedby={error ? `${id}-error` : undefined}
          className={cn("w-full rounded-md border border-slate-300 bg-white px-3 py-2", className)}
          {...props} />
        {error && <p id={`${id}-error`} className="text-sm text-red-700">{error}</p>}
      </div>
    );
  },
);

export function Alert({ tone = "error", children }:
  { tone?: "error" | "success" | "info"; children: ReactNode }) {
  const styles = {
    error: "border-red-300 bg-red-50 text-red-800",
    success: "border-green-300 bg-green-50 text-green-900",
    info: "border-amber-300 bg-amber-50 text-amber-900",
  };
  return (
    <div role={tone === "error" ? "alert" : "status"}
      className={cn("rounded-md border px-3 py-2 text-sm", styles[tone])}>
      {children}
    </div>
  );
}

export const Loading = ({ label = "Loading…" }) => (
  <p role="status" className="py-8 text-center text-slate-600">{label}</p>
);

export const Empty = ({ children }: { children: ReactNode }) => (
  <p className="rounded-lg border border-dashed border-slate-300 py-8 text-center text-slate-600">
    {children}
  </p>
);

export const SampleBadge = () => (
  <span className="rounded bg-amber-100 px-2 py-0.5 text-xs font-semibold text-saffron-700">
    Sample data
  </span>
);

export function Select({ label, children, ...props }:
  ComponentProps<"select"> & { label: string }) {
  const id = useId();
  return (
    <div className="space-y-1">
      <label htmlFor={id} className="block text-sm font-medium">{label}</label>
      <select id={id} className="w-full rounded-md border border-slate-300 bg-white px-3 py-2"
        {...props}>{children}</select>
    </div>
  );
}

export function TextArea({ label, ...props }: ComponentProps<"textarea"> & { label: string }) {
  const id = useId();
  return (
    <div className="space-y-1">
      <label htmlFor={id} className="block text-sm font-medium">{label}</label>
      <textarea id={id} rows={3}
        className="w-full rounded-md border border-slate-300 bg-white px-3 py-2" {...props} />
    </div>
  );
}

export const PageTitle = ({ title, children }: { title: string; children?: ReactNode }) => (
  <header className="mb-6">
    <h1 className="text-2xl font-bold">{title}</h1>
    {children && <p className="mt-1 text-slate-600">{children}</p>}
  </header>
);
