import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { AuthProvider } from "./auth-context";

const {
  replaceMock,
  pushMock,
  pathnameMock,
  authApi,
  setE2eAuthenticated,
  MockApiError,
} = vi.hoisted(() => {
  class MockApiError extends Error {
    status: number;

    constructor(status: number, message: string) {
      super(message);
      this.status = status;
    }
  }

  return {
    replaceMock: vi.fn(),
    pushMock: vi.fn(),
    pathnameMock: vi.fn(() => "/projects"),
    authApi: {
      me: vi.fn(),
      logout: vi.fn(),
    },
    setE2eAuthenticated: vi.fn(),
    MockApiError,
  };
});

vi.mock("next/navigation", () => ({
  usePathname: () => pathnameMock(),
  useRouter: () => ({
    push: pushMock,
    replace: replaceMock,
  }),
}));

vi.mock("@/lib/api", () => ({
  ApiError: MockApiError,
  authApi,
}));

vi.mock("@/lib/e2e-mocks", () => ({
  setE2eAuthenticated,
  useE2eMocks: () => null,
}));

describe("AuthProvider invalid session recovery", () => {
  beforeEach(() => {
    replaceMock.mockReset();
    pushMock.mockReset();
    pathnameMock.mockReset();
    pathnameMock.mockReturnValue("/projects");
    authApi.me.mockReset();
    authApi.logout.mockReset();
    setE2eAuthenticated.mockReset();
  });

  it("clears the invalid session and redirects protected routes to /login", async () => {
    authApi.me.mockRejectedValue(new MockApiError(401, "Invalid or expired session"));
    authApi.logout.mockResolvedValue({ message: "Logged out successfully" });

    renderWithClient(
      <AuthProvider>
        <div>protected shell</div>
      </AuthProvider>,
    );

    await waitFor(() => {
      expect(authApi.logout).toHaveBeenCalledTimes(1);
      expect(replaceMock).toHaveBeenCalledWith("/login");
    });
  });

  it("does not force-logout public routes when auth lookup returns 401", async () => {
    pathnameMock.mockReturnValue("/login");
    authApi.me.mockRejectedValue(new MockApiError(401, "Invalid or expired session"));

    renderWithClient(
      <AuthProvider>
        <div>login screen</div>
      </AuthProvider>,
    );

    await waitFor(() => {
      expect(authApi.me).toHaveBeenCalledTimes(1);
    });

    expect(authApi.logout).not.toHaveBeenCalled();
    expect(replaceMock).not.toHaveBeenCalled();
  });
});

function renderWithClient(ui: ReactNode) {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: {
        retry: false,
      },
      mutations: {
        retry: false,
      },
    },
  });

  return render(
    <QueryClientProvider client={queryClient}>
      {ui}
    </QueryClientProvider>,
  );
}
