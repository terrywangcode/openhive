import { ApiError } from "@/lib/api";

export function isSandboxUnavailableError(error: unknown): boolean {
  return (
    error instanceof ApiError
    && error.status === 503
    && formatErrorMessage(error).toLowerCase().includes("sandbox unavailable")
  );
}

export function shouldRetryDevTasksQuery(failureCount: number, error: unknown): boolean {
  return !isSandboxUnavailableError(error) && failureCount < 1;
}

export function formatErrorMessage(error: unknown): string {
  if (error instanceof Error && error.message.length > 0) {
    return error.message;
  }
  return "Unknown error";
}
