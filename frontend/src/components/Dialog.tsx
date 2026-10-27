import { useEffect, useRef, useState, useSyncExternalStore, type FormEvent } from "react";
import { AlertTriangle, HelpCircle, Lock, Trash2, Undo2, Wallet } from "lucide-react";

/**
 * In-app replacements for window.confirm / window.prompt.
 *   if (!(await askConfirm({ title, message }))) return;
 *   const value = await askAmount({ title, max });  // null when cancelled
 * <DialogHost /> is mounted once at the app root.
 */

type Tone = "primary" | "danger";
type IconName = "lock" | "trash" | "undo" | "wallet" | "warning" | "question";

const ICONS = { lock: Lock, trash: Trash2, undo: Undo2, wallet: Wallet, warning: AlertTriangle, question: HelpCircle };

interface BaseOptions {
  title: string;
  message?: string;
  confirmLabel?: string;
  cancelLabel?: string;
  tone?: Tone;
  icon?: IconName;
}

export interface AmountOptions extends BaseOptions {
  label?: string;
  max?: number;
  formatAmount?: (value: number) => string;
}

type Request =
  | { kind: "confirm"; options: BaseOptions; resolve: (value: boolean) => void }
  | { kind: "amount"; options: AmountOptions; resolve: (value: string | null) => void };

let active: Request | null = null;
const listeners = new Set<() => void>();

function show(request: Request) {
  // A new dialog cancels one that is still open.
  if (active) settle(active, false);
  active = request;
  listeners.forEach((listener) => listener());
}

function settle(request: Request, value: boolean | string | null) {
  if (request.kind === "confirm") request.resolve(value === true);
  else request.resolve(typeof value === "string" ? value : null);
  if (active === request) {
    active = null;
    listeners.forEach((listener) => listener());
  }
}

export function askConfirm(options: BaseOptions): Promise<boolean> {
  return new Promise((resolve) => show({ kind: "confirm", options, resolve }));
}

export function askAmount(options: AmountOptions): Promise<string | null> {
  return new Promise((resolve) => show({ kind: "amount", options, resolve }));
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function DialogHost() {
  const request = useSyncExternalStore(subscribe, () => active, () => null);
  const [amount, setAmount] = useState("");
  const [amountError, setAmountError] = useState<string | null>(null);
  const confirmRef = useRef<HTMLButtonElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (!request) return;
    setAmount("");
    setAmountError(null);
    const focusTarget = request.kind === "amount" ? inputRef.current : confirmRef.current;
    focusTarget?.focus();
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") settle(request, null);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [request]);

  if (!request) return null;
  const { options } = request;
  const tone = options.tone ?? "primary";
  const Icon = ICONS[options.icon ?? (tone === "danger" ? "warning" : "question")];

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!request) return;
    if (request.kind === "confirm") {
      settle(request, true);
      return;
    }
    const value = Number(amount);
    const { max, formatAmount } = request.options;
    if (!(value > 0)) {
      setAmountError("Enter an amount above 0.");
      return;
    }
    if (max !== undefined && value > max) {
      setAmountError(`That's more than the open balance (${formatAmount ? formatAmount(max) : max}).`);
      return;
    }
    settle(request, amount);
  }

  return (
    <div className="dialog-backdrop" role="presentation" onMouseDown={() => settle(request, null)}>
      <form
        className={`dialog dialog-${tone}`}
        role="alertdialog"
        aria-modal="true"
        aria-labelledby="dialog-title"
        aria-describedby={options.message ? "dialog-message" : undefined}
        onMouseDown={(event) => event.stopPropagation()}
        onSubmit={submit}
      >
        <div className="dialog-body">
          <span className="dialog-icon" aria-hidden="true"><Icon size={20} /></span>
          <div className="dialog-copy">
            <h2 id="dialog-title">{options.title}</h2>
            {options.message ? <p id="dialog-message">{options.message}</p> : null}
            {request.kind === "amount" ? (
              <label className="field dialog-field">
                <span>{request.options.label ?? "Amount"}</span>
                <input
                  ref={inputRef}
                  type="number"
                  min="0.01"
                  step="0.01"
                  inputMode="decimal"
                  placeholder="0.00"
                  value={amount}
                  aria-invalid={amountError ? true : undefined}
                  onChange={(event) => { setAmount(event.target.value); setAmountError(null); }}
                />
                {amountError ? <small className="dialog-error">{amountError}</small> : null}
              </label>
            ) : null}
          </div>
        </div>
        <div className="dialog-actions">
          <button className="button button-secondary" type="button" onClick={() => settle(request, null)}>
            {options.cancelLabel ?? "Cancel"}
          </button>
          <button ref={confirmRef} className={`button ${tone === "danger" ? "button-danger" : "button-primary"}`} type="submit">
            {options.confirmLabel ?? "Confirm"}
          </button>
        </div>
      </form>
    </div>
  );
}
