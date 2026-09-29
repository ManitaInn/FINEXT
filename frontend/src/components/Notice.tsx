import type { ReactNode } from "react";
import { AlertCircle, CheckCircle2, Info } from "lucide-react";

interface NoticeProps {
  kind: "error" | "success" | "info";
  children: ReactNode;
}

export default function Notice({ kind, children }: NoticeProps) {
  const Icon = kind === "error" ? AlertCircle : kind === "success" ? CheckCircle2 : Info;
  return (
    <div className={`notice notice-${kind}`} role={kind === "error" ? "alert" : "status"}>
      <Icon size={17} aria-hidden="true" />
      <span>{children}</span>
    </div>
  );
}