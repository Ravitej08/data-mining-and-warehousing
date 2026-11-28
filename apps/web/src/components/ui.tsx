import { useState, type ButtonHTMLAttributes, type InputHTMLAttributes, type KeyboardEvent } from "react";
import { Link } from "react-router-dom";

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "secondary" | "ghost";
};

export function Button({ className = "", variant = "primary", ...props }: ButtonProps) {
  return <button className={`button button--${variant} ${className}`.trim()} {...props} />;
}

type InputProps = InputHTMLAttributes<HTMLInputElement> & {
  inputId: string;
  label: string;
  helpText?: string;
  error?: string;
};

export function Input({ inputId, label, helpText, error, className = "", ...props }: InputProps) {
  const descriptionId = helpText || error ? `${inputId}-description` : undefined;
  return (
    <div className="field">
      <label className="field__label" htmlFor={inputId}>{label}</label>
      <input
        id={inputId}
        className={`input ${error ? "input--error" : ""} ${className}`.trim()}
        aria-invalid={Boolean(error)}
        aria-describedby={descriptionId}
        {...props}
      />
      {(helpText || error) && (
        <span className={error ? "field__error" : "field__help"} id={descriptionId}>
          {error ?? helpText}
        </span>
      )}
    </div>
  );
}

export function Card({
  children,
  className = "",
}: {
  children: React.ReactNode;
  className?: string;
}) {
  return <section className={`card ${className}`.trim()}>{children}</section>;
}

export function Badge({
  children,
  tone = "neutral",
}: {
  children: React.ReactNode;
  tone?: "neutral" | "teal" | "amber" | "navy";
}) {
  return <span className={`badge badge--${tone}`}>{children}</span>;
}

type TabItem = { label: string; value: string; disabled?: boolean };

export function Tabs({
  items,
  value,
  defaultValue,
  onChange,
  label,
}: {
  items: TabItem[];
  value?: string;
  defaultValue?: string;
  onChange?: (value: string) => void;
  label: string;
}) {
  const [internalValue, setInternalValue] = useState(defaultValue ?? items[0]?.value ?? "");
  const activeValue = value ?? internalValue;
  const selectTab = (nextValue: string) => {
    if (value === undefined) setInternalValue(nextValue);
    onChange?.(nextValue);
  };
  const handleKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
    event.preventDefault();
    const activeIndex = items.findIndex((item) => item.value === activeValue);
    const direction = event.key === "ArrowRight" ? 1 : -1;
    for (let step = 1; step <= items.length; step += 1) {
      const nextIndex = (activeIndex + direction * step + items.length * step) % items.length;
      if (items[nextIndex].disabled) continue;
      selectTab(items[nextIndex].value);
      event.currentTarget.querySelectorAll<HTMLButtonElement>('[role="tab"]')[nextIndex]?.focus();
      break;
    }
  };

  return (
    <div className="tabs" role="tablist" aria-label={label} onKeyDown={handleKeyDown}>
      {items.map((item) => (
        <button
          key={item.value}
          className={`tabs__tab ${item.value === activeValue ? "is-active" : ""}`}
          type="button"
          role="tab"
          aria-selected={item.value === activeValue}
          aria-disabled={item.disabled || undefined}
          disabled={item.disabled}
          tabIndex={item.value === activeValue ? 0 : -1}
          onClick={() => selectTab(item.value)}
        >
          {item.label}
        </button>
      ))}
    </div>
  );
}

export type BreadcrumbItem = { label: string; to?: string };

export function Breadcrumbs({ items }: { items: BreadcrumbItem[] }) {
  return (
    <nav className="breadcrumbs" aria-label="Breadcrumb">
      <ol>
        {items.map((item, index) => (
          <li key={`${item.label}-${index}`}>
            {item.to && index < items.length - 1 ? (
              <Link to={item.to}>{item.label}</Link>
            ) : (
              <span aria-current={index === items.length - 1 ? "page" : undefined}>{item.label}</span>
            )}
          </li>
        ))}
      </ol>
    </nav>
  );
}

export function PageHeader({
  eyebrow,
  title,
  description,
  action,
}: {
  eyebrow?: string;
  title: string;
  description: string;
  action?: React.ReactNode;
}) {
  return (
    <header className="page-heading">
      <div>
        {eyebrow && <p className="eyebrow">{eyebrow}</p>}
        <h1>{title}</h1>
        <p className="page-heading__description">{description}</p>
      </div>
      {action && <div className="page-heading__action">{action}</div>}
    </header>
  );
}

export function LoadingState({ label = "Loading" }: { label?: string }) {
  return (
    <div className="state-card" role="status" aria-live="polite">
      <span className="loading-spinner" aria-hidden="true" />
      <span>{label}</span>
    </div>
  );
}

export function EmptyState({
  title,
  children,
}: {
  title: string;
  children: React.ReactNode;
}) {
  return (
    <div className="state-card state-card--empty">
      <span className="state-card__mark" aria-hidden="true">—</span>
      <h3>{title}</h3>
      <p>{children}</p>
    </div>
  );
}

export function ErrorState({
  title = "This view is unavailable",
  children,
  onRetry,
}: {
  title?: string;
  children: React.ReactNode;
  onRetry?: () => void;
}) {
  return (
    <div className="state-card state-card--error" role="alert">
      <span className="state-card__mark" aria-hidden="true">!</span>
      <h3>{title}</h3>
      <p>{children}</p>
      {onRetry && <Button variant="secondary" onClick={onRetry}>Try again</Button>}
    </div>
  );
}
