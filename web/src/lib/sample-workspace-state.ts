"use client";

import { useMemo, useState } from "react";
import { applySampleReviewDecision, buildSampleWorkspace, SAMPLE_PROJECT_ID } from "@/lib/sample-workspace";
import type { SampleWorkspaceLanguageCode } from "@/lib/i18n/sample-workspace-catalogs";
import type { SampleReviewDecision, SampleWorkspaceFixture } from "@/lib/sample-workspace-types";

const SAMPLE_REVIEW_DECISION_STORAGE_KEY = "openhive.sample-workspace.review-decision";

function isSampleProjectId(projectId: string): boolean {
  return projectId === SAMPLE_PROJECT_ID;
}

function readStoredDecision(storage: Pick<Storage, "getItem">): SampleReviewDecision {
  const stored = storage.getItem(SAMPLE_REVIEW_DECISION_STORAGE_KEY);
  if (stored === "approved" || stored === "rejected") {
    return stored;
  }
  return "pending";
}

function writeStoredDecision(
  storage: Pick<Storage, "setItem" | "removeItem">,
  decision: SampleReviewDecision,
): void {
  if (decision === "pending") {
    storage.removeItem(SAMPLE_REVIEW_DECISION_STORAGE_KEY);
    return;
  }

  storage.setItem(SAMPLE_REVIEW_DECISION_STORAGE_KEY, decision);
}

export function useSampleWorkspaceState(
  projectId: string,
  language: SampleWorkspaceLanguageCode,
): {
  sampleWorkspace: SampleWorkspaceFixture | null;
  reviewDecision: SampleReviewDecision;
  setReviewDecision: (decision: SampleReviewDecision) => void;
} {
  const isSample = isSampleProjectId(projectId);
  const [reviewDecision, setReviewDecisionState] = useState<SampleReviewDecision>(() => {
    if (!isSample || typeof window === "undefined") {
      return "pending";
    }

    try {
      return readStoredDecision(window.sessionStorage);
    } catch {
      return "pending";
    }
  });

  const sampleWorkspace = useMemo(() => {
    if (!isSample) {
      return null;
    }

    const baseWorkspace = buildSampleWorkspace(language);
    return reviewDecision === "pending"
      ? baseWorkspace
      : applySampleReviewDecision(baseWorkspace, reviewDecision, language);
  }, [isSample, language, reviewDecision]);

  const setReviewDecision = (decision: SampleReviewDecision) => {
    setReviewDecisionState(decision);
    if (!isSample) {
      return;
    }

    try {
      writeStoredDecision(window.sessionStorage, decision);
    } catch {
      // Ignore storage failures and keep in-memory state for the current render.
    }
  };

  return {
    sampleWorkspace,
    reviewDecision,
    setReviewDecision,
  };
}
