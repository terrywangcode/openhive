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

export function isTerminalDevTaskRuntimeEvent(event: DevTaskRuntimeEvent): boolean {
  return event.event_kind === "lifecycle" ? (event.payload.terminal ?? false) : false;
}

function assertNever(value: never): never {
  throw new Error(`Unhandled runtime event: ${JSON.stringify(value)}`);
}
