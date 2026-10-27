import { useEffect, useState } from "react";
import { CloudOff, LoaderCircle, RefreshCw } from "lucide-react";

import { api, type SyncStatus } from "../lib/api";
import { describeError } from "../lib/errors";
import { askConfirm } from "./Dialog";
import Notice from "./Notice";

const POLL_MS = 20_000;

/** Shown while Supabase is unreachable or offline entries still need to reach it. */
export default function SyncBanner() {
  const [status, setStatus] = useState<SyncStatus | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let current = true;
    function load() {
      api.getSyncStatus()
        .then((result) => { if (current) setStatus(result); })
        .catch(() => { /* the page itself reports connection problems */ });
    }
    load();
    const timer = window.setInterval(load, POLL_MS);
    return () => { current = false; window.clearInterval(timer); };
  }, []);

  async function act(action: () => Promise<SyncStatus>) {
    setBusy(true);
    setError(null);
    try {
      setStatus(await action());
    } catch (cause) {
      setError(describeError(cause));
    } finally {
      setBusy(false);
    }
  }

  if (!status || status.mode === "local_only") return null;
  const offline = status.mode === "offline";
  if (!offline && status.pending === 0 && status.failed.length === 0) return null;

  return (
    <div className="sync-banner">
      {offline ? (
        <Notice kind="info">
          <strong><CloudOff size={14} aria-hidden="true" /> Working offline.</strong>{" "}
          Supabase can't be reached, so changes are saved on this computer
          {status.pending ? ` (${status.pending} waiting)` : ""} and will sync automatically when the connection returns.
          Creating a new account or business needs the connection.
        </Notice>
      ) : status.pending > 0 ? (
        <Notice kind="info">
          <LoaderCircle size={14} className="spin" aria-hidden="true" /> Syncing {status.pending} offline change{status.pending === 1 ? "" : "s"} to Supabase…
        </Notice>
      ) : null}
      {status.failed.map((entry) => (
        <Notice kind="error" key={entry.id}>
          <strong>An offline change could not be synced:</strong> {entry.summary}. {entry.error}
          {" "}Changes made after it are waiting until it is resolved.
          <span className="sync-banner-actions">
            <button className="button button-secondary" type="button" disabled={busy} onClick={() => void act(api.retrySync)}>
              <RefreshCw size={14} /> Retry
            </button>
            <button className="button button-secondary" type="button" disabled={busy} onClick={() => {
              void askConfirm({
                title: "Discard this offline change?",
                message: "It will not be saved online and will disappear from this computer. This can't be undone.",
                confirmLabel: "Discard change",
                tone: "danger",
                icon: "trash",
              }).then((confirmed) => {
                if (confirmed) void act(() => api.discardSyncEntry(entry.id));
              });
            }}>
              Discard
            </button>
          </span>
        </Notice>
      ))}
      {error ? <Notice kind="error">{error}</Notice> : null}
    </div>
  );
}
