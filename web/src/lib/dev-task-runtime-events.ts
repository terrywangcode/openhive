import type {
  DevTaskArtifactReadyEventInfo,
  DevTaskLifecycleEventInfo,
  DevTaskStderrEventInfo,
  DevTaskStdoutEventInfo,
} from "@/types/api";

export type DevTaskRuntimeEvent =
  | DevTaskArtifactReadyEventInfo
  | DevTaskLifecycleEventInfo
  | DevTaskStdoutEventInfo
  | DevTaskStderrEventInfo;

export function summarizeDevTaskRuntimeEvent(event: DevTaskRuntimeEvent): string {
  switch (event.event_kind) {
    case "lifecycle":
      return event.payload.error ?? event.payload.summary ?? event.payload.status;
    case "stdout":
    case "stderr":
      return event.payload.line;
    case "artifact_ready":
      return `${event.payload.kind}: ${event.payload.path}`;
    default:
      return assertNever(event);
  }
}

export function getDevTaskRuntimeEventProgress(event: DevTaskRuntimeEvent): { label: string; percent: number | null } | null {
  if (event.event_kind !== "lifecycle") {
    return null;
  }
  const percent = typeof event.payload.progress_percent === "number" ? event.payload.progress_percent : null;
  const rawLabel = event.payload.phase_label ?? event.payload.phase ?? null;
  const checkpointLabel =
    event.payload.durable && typeof event.payload.checkpoint_sequence_no === "number"
      ? `Checkpoint #${event.payload.checkpoint_sequence_no}`
      : null;
  const label = checkpointLabel && rawLabel ? `${checkpointLabel}: ${rawLabel}` : checkpointLabel ?? rawLabel;
  if (!label && percent === null) {
    return null;
  }
  return {
    label: label ?? "Progress",
    percent,
  };
}

export function isTerminalDevTaskRuntimeEvent(event: DevTaskRuntimeEvent): boolean {
  return event.event_kind === "lifecycle" ? (event.payload.terminal ?? false) : false;
}

function assertNever(value: never): never {
  throw new Error(`Unhandled runtime event: ${JSON.stringify(value)}`);
}
