export type ProjectSetupStepStatus = "complete" | "ready" | "action" | "upcoming";

export interface ProjectSetupProgressInput {
  keeperSessionCount: number;
  localRoomCount: number;
  channelCount: number;
  hasKeeperChannel: boolean;
}

export interface ProjectSetupProgress {
  metrics: ProjectSetupProgressInput;
  steps: {
    localValidation: { status: ProjectSetupStepStatus };
    scoutCoverage: { status: ProjectSetupStepStatus };
    connectedMessaging: { status: ProjectSetupStepStatus };
  };
}

export function getProjectSetupProgress(
  input: ProjectSetupProgressInput,
): ProjectSetupProgress {
  const localValidationStatus: ProjectSetupStepStatus =
    input.keeperSessionCount > 0 ? "complete" : "action";

  const scoutCoverageStatus: ProjectSetupStepStatus =
    input.localRoomCount > 0
      ? "complete"
      : input.keeperSessionCount > 0
        ? "ready"
        : "upcoming";

  const connectedMessagingStatus: ProjectSetupStepStatus =
    input.hasKeeperChannel
      ? "ready"
      : input.channelCount > 0 || input.keeperSessionCount > 0 || input.localRoomCount > 0
        ? "action"
        : "upcoming";

  return {
    metrics: input,
    steps: {
      localValidation: { status: localValidationStatus },
      scoutCoverage: { status: scoutCoverageStatus },
      connectedMessaging: { status: connectedMessagingStatus },
    },
  };
}
