import { describe, expect, it } from "vitest";
import { getProjectSetupProgress } from "./project-setup-progress";

describe("getProjectSetupProgress", () => {
  it("starts with local validation as the first required action", () => {
    expect(
      getProjectSetupProgress({
        keeperSessionCount: 0,
        localRoomCount: 0,
        channelCount: 0,
        hasKeeperChannel: false,
      }),
    ).toEqual({
      metrics: {
        keeperSessionCount: 0,
        localRoomCount: 0,
        channelCount: 0,
        hasKeeperChannel: false,
      },
      steps: {
        localValidation: { status: "action" },
        scoutCoverage: { status: "upcoming" },
        connectedMessaging: { status: "upcoming" },
      },
    });
  });

  it("unlocks Scout coverage after the first Keeper validation session", () => {
    expect(
      getProjectSetupProgress({
        keeperSessionCount: 1,
        localRoomCount: 0,
        channelCount: 0,
        hasKeeperChannel: false,
      }).steps,
    ).toEqual({
      localValidation: { status: "complete" },
      scoutCoverage: { status: "ready" },
      connectedMessaging: { status: "action" },
    });
  });

  it("marks Scout coverage complete when a local room exists", () => {
    expect(
      getProjectSetupProgress({
        keeperSessionCount: 2,
        localRoomCount: 1,
        channelCount: 0,
        hasKeeperChannel: false,
      }).steps,
    ).toEqual({
      localValidation: { status: "complete" },
      scoutCoverage: { status: "complete" },
      connectedMessaging: { status: "action" },
    });
  });

  it("keeps connected messaging actionable until one channel is designated for Keeper", () => {
    expect(
      getProjectSetupProgress({
        keeperSessionCount: 2,
        localRoomCount: 1,
        channelCount: 2,
        hasKeeperChannel: false,
      }).steps.connectedMessaging.status,
    ).toBe("action");
  });

  it("treats connected messaging as ready once a Keeper channel exists", () => {
    expect(
      getProjectSetupProgress({
        keeperSessionCount: 2,
        localRoomCount: 1,
        channelCount: 2,
        hasKeeperChannel: true,
      }).steps.connectedMessaging.status,
    ).toBe("ready");
  });
});
