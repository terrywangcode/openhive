"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { adminApi, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { useE2eMocks } from "@/lib/e2e-mocks";
import type {
  AddUserRequest,
  AuthorizedUser,
  InviteCodeInfo,
  ReissueActivationResponse,
} from "@/types/api";

export default function AdminPage() {
  const { user, isLoading } = useAuth();
  const router = useRouter();
  const e2eMocks = useE2eMocks();

  const effectiveUser = e2eMocks ? (e2eMocks.authenticated ? e2eMocks.mockUser : null) : user;
  const effectiveLoading = e2eMocks ? false : isLoading;

  useEffect(() => {
    if (!effectiveLoading && (!effectiveUser || effectiveUser.role !== "admin")) {
      router.replace("/projects");
    }
  }, [effectiveUser, effectiveLoading, router]);

  if (effectiveLoading || !effectiveUser || effectiveUser.role !== "admin") {
    return (
      <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
        <div className="text-gray-500 text-sm">Loading...</div>
      </div>
    );
  }

  return (
    <div
      data-testid="admin-page-container"
      className="mx-auto max-w-7xl space-y-10 px-4 py-8 sm:px-6 lg:px-8"
    >
      <h1 className="text-2xl font-bold text-gray-900">Admin</h1>
      <UsersSection />
      <InviteCodesSection />
    </div>
  );
}

function FeishuBindingTooltip() {
  return (
    <div className="group relative inline-flex items-center">
      <button
        type="button"
        aria-label="Feishu binding guidance"
        className="inline-flex h-5 w-5 items-center justify-center rounded-full border border-gray-300 text-[11px] font-semibold text-gray-500 transition-colors hover:border-blue-300 hover:text-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-500"
      >
        i
      </button>
      <div className="pointer-events-none absolute right-0 top-7 z-10 w-64 rounded-lg border border-slate-200 bg-slate-900 px-3 py-2 text-[11px] leading-5 text-slate-50 opacity-0 shadow-lg transition-opacity duration-150 group-hover:opacity-100 group-focus-within:opacity-100">
        Use Feishu binding only as an admin override. Normal onboarding should go through
        Dashboard activation and existing-account binding first.
      </div>
    </div>
  );
}

// ============================================================================
// Users Section
// ============================================================================

function UsersSection() {
  const queryClient = useQueryClient();
  const e2eMocks = useE2eMocks();
  const [formData, setFormData] = useState<AddUserRequest>({
    username: "",
    password: "",
    role: "pm",
    activation_mode: "pending_activation",
  });
  const [formError, setFormError] = useState<string | null>(null);
  const [activationNotice, setActivationNotice] = useState<{
    user: AuthorizedUser;
    activation_url: string | null;
    context: "created" | "reissued";
  } | null>(null);
  const [copiedActivationUsername, setCopiedActivationUsername] = useState<string | null>(null);
  const [activationCopyError, setActivationCopyError] = useState(false);
  const [resetTarget, setResetTarget] = useState<AuthorizedUser | null>(null);
  const [bindingTarget, setBindingTarget] = useState<AuthorizedUser | null>(null);

  const usersQuery = useQuery({
    queryKey: ["admin", "users"],
    queryFn: () => adminApi.listUsers(),
    enabled: !e2eMocks,
  });
  const users = e2eMocks ? e2eMocks.mockAdminUsers : (usersQuery.data ?? []);
  const isPending = e2eMocks ? false : usersQuery.isPending;
  const error = e2eMocks ? null : usersQuery.error;

  const addUser = useMutation({
    mutationFn: (data: AddUserRequest) => adminApi.addUser(data),
    onSuccess: (result) => {
      void queryClient.invalidateQueries({ queryKey: ["admin", "users"] });
      setActivationNotice({
        user: result.user,
        activation_url: result.activation_url ?? null,
        context: "created",
      });
      setFormData({
        username: "",
        password: "",
        role: "pm",
        activation_mode: "pending_activation",
      });
      setCopiedActivationUsername(null);
      setActivationCopyError(false);
      setFormError(null);
    },
    onError: (err) => {
      setActivationNotice(null);
      setCopiedActivationUsername(null);
      setActivationCopyError(false);
      setFormError(err instanceof ApiError ? err.message : "Failed to add user");
    },
  });

  const reissueActivation = useMutation({
    mutationFn: (username: string) => adminApi.reissueActivation(username),
    onSuccess: async (result: ReissueActivationResponse) => {
      await queryClient.invalidateQueries({ queryKey: ["admin", "users"] });
      setActivationNotice({
        user: result.user,
        activation_url: result.activation_url ?? null,
        context: "reissued",
      });
      setCopiedActivationUsername(null);
      setActivationCopyError(false);
      setFormError(null);
    },
    onError: (err) => {
      setFormError(err instanceof ApiError ? err.message : "Failed to reissue activation");
    },
  });

  const copyActivationLink = async () => {
    if (!activationNotice?.activation_url) return;
    try {
      await navigator.clipboard.writeText(activationNotice.activation_url);
      setCopiedActivationUsername(activationNotice.user.username);
      setActivationCopyError(false);
    } catch {
      setCopiedActivationUsername(null);
      setActivationCopyError(true);
    }
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!formData.username.trim()) return;
    if (formData.activation_mode === "active" && !formData.password?.trim()) return;
    addUser.mutate({
      ...formData,
      username: formData.username.trim(),
      password: formData.password?.trim() || undefined,
      role: "pm",
    });
  };

  return (
    <section>
      <h2 className="text-lg font-semibold text-gray-900 mb-4">Authorized Users</h2>
      <p className="mb-4 text-sm text-gray-500">
        New PM users should usually start as pending activation so they finish account setup in the
        Dashboard with the same flow used after GatewayBot invite admission.
      </p>

      {/* Add user form */}
      <form
        onSubmit={handleSubmit}
        className="mb-6 space-y-4 rounded-lg border bg-gray-50 p-4"
      >
        <div className="flex flex-col gap-3 md:flex-row">
          <input
            type="text"
            placeholder="Username"
            value={formData.username}
            onChange={(e) =>
              setFormData((prev) => ({ ...prev, username: e.target.value }))
            }
            className="flex-1 rounded border px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
          />
          {formData.activation_mode === "active" && (
            <input
              type="password"
              placeholder="Temporary Password"
              value={formData.password ?? ""}
              onChange={(e) =>
                setFormData((prev) => ({ ...prev, password: e.target.value }))
              }
              className="flex-1 rounded border px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
            />
          )}
          <button
            type="submit"
            disabled={addUser.isPending}
            className="px-4 py-2 bg-blue-600 text-white text-sm rounded hover:bg-blue-700 disabled:opacity-60 transition-colors"
          >
            {addUser.isPending ? "Adding..." : "Add User"}
          </button>
        </div>

        <div className="flex flex-col gap-2 text-sm text-gray-700">
          <label className="inline-flex items-center gap-2">
            <input
              type="radio"
              name="activation-mode"
              checked={formData.activation_mode === "pending_activation"}
              onChange={() =>
                setFormData((prev) => ({
                  ...prev,
                  activation_mode: "pending_activation",
                  password: "",
                }))
              }
            />
            <span>Require dashboard activation (recommended)</span>
          </label>
          <label className="inline-flex items-center gap-2">
            <input
              type="radio"
              name="activation-mode"
              checked={formData.activation_mode === "active"}
              onChange={() =>
                setFormData((prev) => ({ ...prev, activation_mode: "active" }))
              }
            />
            <span>Set an immediate password now</span>
          </label>
        </div>

        <p className="text-xs text-gray-500">
          Pending activation keeps first-time setup consistent with the GatewayBot invite flow and
          sends the user through the Dashboard activation page.
        </p>
      </form>

      {formError && (
        <div className="mb-4 px-3 py-2 bg-red-50 text-red-700 text-sm rounded border border-red-200">
          {formError}
        </div>
      )}

      {activationNotice && (
        <div className="mb-4 rounded border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-900">
          <p className="font-medium">
            User `{activationNotice.user.username}`{" "}
            {activationNotice.context === "created" ? "created" : "updated"} as{" "}
            {activationNotice.user.status === "pending_activation" ? "pending activation" : "active"}.
          </p>
          {activationNotice.activation_url ? (
            <>
              <p className="mt-1">
                Share this activation link with the user so they can finish setup in the Dashboard.
              </p>
              <div className="mt-3 flex flex-wrap items-center gap-3">
                <button
                  type="button"
                  onClick={() => void copyActivationLink()}
                  className={`inline-flex rounded-md border px-3 py-2 text-sm font-medium transition-colors ${
                    copiedActivationUsername === activationNotice.user.username
                      ? "border-emerald-300 bg-white text-emerald-700"
                      : "border-emerald-300 bg-white text-emerald-900 hover:bg-emerald-100"
                  }`}
                >
                  {copiedActivationUsername === activationNotice.user.username ? "Copied" : "Copy Link"}
                </button>
                <span className="text-xs text-emerald-800">
                  Send this link to the user so they can complete account setup.
                </span>
              </div>
              <p className="mt-2 break-all font-mono text-xs text-emerald-800">
                {activationNotice.activation_url}
              </p>
              {activationCopyError && (
                <p className="mt-2 text-xs text-red-700">
                  Failed to copy. Please copy the activation link manually.
                </p>
              )}
            </>
          ) : (
            <p className="mt-1">
              This account can sign in immediately with the password you set.
            </p>
          )}
        </div>
      )}

      {/* Users table */}
      {isPending ? (
        <div className="text-gray-500 text-sm">Loading users...</div>
      ) : error ? (
        <div className="text-red-600 text-sm">
          Failed to load users. Admin access required.
        </div>
      ) : users.length === 0 ? (
        <div className="text-gray-500 text-sm">No authorized users.</div>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-sm bg-white border rounded-lg overflow-hidden">
            <thead className="bg-gray-50 border-b">
              <tr>
                <th className="text-left px-4 py-3 font-medium text-gray-700">Username</th>
                <th className="text-left px-4 py-3 font-medium text-gray-700">Role</th>
                <th className="text-left px-4 py-3 font-medium text-gray-700">Status</th>
                <th className="text-left px-4 py-3 font-medium text-gray-700">Activation</th>
                <th className="text-left px-4 py-3 font-medium text-gray-700">Feishu ID</th>
                <th className="text-left px-4 py-3 font-medium text-gray-700">Invited by</th>
                <th className="text-left px-4 py-3 font-medium text-gray-700">Added</th>
                <th className="text-left px-4 py-3 font-medium text-gray-700">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {users.map((user) => (
                <tr key={user.username} className="hover:bg-gray-50">
                  <td className="px-4 py-3 font-mono text-xs">{user.username}</td>
                  <td className="px-4 py-3">
                    <RoleBadge role={user.role} />
                  </td>
                  <td className="px-4 py-3">
                    <UserStatusBadge status={user.status ?? "active"} />
                  </td>
                  <td className="px-4 py-3 text-xs text-gray-600">
                    {user.status === "pending_activation" && user.activation_expires_at ? (
                      <>
                        <div>Expires</div>
                        <div className="font-mono text-[11px] text-gray-500">
                          {new Date(user.activation_expires_at).toLocaleString()}
                        </div>
                      </>
                    ) : (
                      <span className="text-gray-400">--</span>
                    )}
                  </td>
                  <td className="px-4 py-3 font-mono text-xs text-gray-600">
                    {user.feishu_user_id ?? <span className="text-gray-400">--</span>}
                  </td>
                  <td className="px-4 py-3 text-gray-600 font-mono text-xs">
                    {user.invited_by ?? <span className="text-gray-400">--</span>}
                  </td>
                  <td className="px-4 py-3 text-gray-500">
                    {new Date(user.created_at).toLocaleDateString()}
                  </td>
                  <td className="px-4 py-3">
                    <div className="flex flex-wrap items-center gap-3">
                      <button
                        onClick={() => setBindingTarget(user)}
                        className="text-xs text-blue-600 hover:text-blue-800 hover:underline"
                      >
                        {user.feishu_user_id ? "Edit Feishu ID" : "Bind Feishu ID"}
                      </button>
                      <FeishuBindingTooltip />
                      <button
                        onClick={() => setResetTarget(user)}
                        className="text-xs text-amber-600 hover:text-amber-800 hover:underline"
                      >
                        Reset Password
                      </button>
                      {user.status === "pending_activation" && (
                        <button
                          onClick={() => reissueActivation.mutate(user.username)}
                          disabled={reissueActivation.isPending}
                          className="text-xs text-emerald-700 hover:text-emerald-900 hover:underline disabled:opacity-50"
                        >
                          {reissueActivation.isPending ? "Reissuing..." : "Reissue Activation"}
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>

          {bindingTarget && (
            <FeishuBindingModal
              user={bindingTarget}
              onClose={() => setBindingTarget(null)}
            />
          )}

          {resetTarget && (
            <ResetPasswordModal
              user={resetTarget}
              onClose={() => setResetTarget(null)}
            />
          )}
        </div>
      )}
    </section>
  );
}

function UserStatusBadge({ status }: { status: "pending_activation" | "active" | "disabled" }) {
  const styles: Record<string, string> = {
    pending_activation: "bg-amber-100 text-amber-800",
    active: "bg-emerald-100 text-emerald-800",
    disabled: "bg-slate-200 text-slate-700",
  };
  const labels: Record<string, string> = {
    pending_activation: "Pending activation",
    active: "Active",
    disabled: "Disabled",
  };
  return (
    <span className={`inline-flex rounded-full px-2 py-0.5 text-xs font-medium ${styles[status] ?? styles.active}`}>
      {labels[status] ?? status}
    </span>
  );
}

// ============================================================================
// Invite Codes Section
// ============================================================================

function InviteCodesSection() {
  const queryClient = useQueryClient();
  const e2eMocks = useE2eMocks();
  const [expiresHours, setExpiresHours] = useState(72);
  const [createError, setCreateError] = useState<string | null>(null);
  const [createdCode, setCreatedCode] = useState<InviteCodeInfo | null>(null);
  const [copiedCommandCode, setCopiedCommandCode] = useState<string | null>(null);
  const [copyErrorCode, setCopyErrorCode] = useState<string | null>(null);

  const codesQuery = useQuery({
    queryKey: ["admin", "invite-codes"],
    queryFn: () => adminApi.listInviteCodes(),
    enabled: !e2eMocks,
  });
  const codes = e2eMocks ? e2eMocks.mockInviteCodes : (codesQuery.data ?? []);
  const isPending = e2eMocks ? false : codesQuery.isPending;
  const error = e2eMocks ? null : codesQuery.error;

  const createCode = useMutation({
    mutationFn: () => adminApi.createInviteCode({ expires_in_hours: expiresHours }),
    onSuccess: (code) => {
      void queryClient.invalidateQueries({ queryKey: ["admin", "invite-codes"] });
      setCreatedCode(code);
      setCopiedCommandCode(null);
      setCopyErrorCode(null);
      setCreateError(null);
    },
    onError: (err) => {
      setCreatedCode(null);
      setCopiedCommandCode(null);
      setCopyErrorCode(null);
      setCreateError(
        err instanceof ApiError ? err.message : "Failed to create invite code",
      );
    },
  });

  const copyInviteCommand = async (code: string) => {
    const inviteCommand = `invite code ${code}`;
    try {
      await navigator.clipboard.writeText(inviteCommand);
      setCopiedCommandCode(code);
      setCopyErrorCode(null);
    } catch {
      setCopiedCommandCode(null);
      setCopyErrorCode(code);
    }
  };

  return (
    <section>
      <h2 className="text-lg font-semibold text-gray-900 mb-4">Invite Codes</h2>
      <p className="mb-4 text-sm text-gray-500">
        Invite codes are for platform admission through GatewayBot. Generate a code, then send the
        full command to the user so they can paste it into a private chat with GatewayBot. They
        are not the same as project Keeper pairing codes.
      </p>

      {/* Generate form */}
      <div className="flex gap-3 mb-6 p-4 bg-gray-50 rounded-lg border">
        <select
          value={expiresHours}
          onChange={(e) => setExpiresHours(Number(e.target.value))}
          className="border rounded px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
        >
          <option value={24}>24 hours</option>
          <option value={72}>72 hours</option>
          <option value={168}>7 days</option>
        </select>
        <button
          onClick={() => createCode.mutate()}
          disabled={createCode.isPending}
          className="px-4 py-2 bg-blue-600 text-white text-sm rounded hover:bg-blue-700 disabled:opacity-60 transition-colors"
        >
          {createCode.isPending ? "Generating..." : "Generate Code"}
        </button>
      </div>

      {createError && (
        <div className="mb-4 px-3 py-2 bg-red-50 text-red-700 text-sm rounded border border-red-200">
          {createError}
        </div>
      )}

      {createdCode && (
        <div className="mb-6 rounded-md border border-blue-200 bg-blue-50/70 p-4">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div className="min-w-0 flex-1">
              <div className="text-xs uppercase tracking-wide text-gray-500">Send This Exact Message</div>
              <div className="mt-1 rounded-md bg-gray-900 px-3 py-2 font-mono text-xl font-semibold text-white">
                {`invite code ${createdCode.code}`}
              </div>
              <div className="mt-2 text-sm text-gray-600">
                Send it to the user and ask them to paste it into a private chat with GatewayBot in
                Feishu exactly as shown.
              </div>
              <div className="mt-1 text-xs text-gray-500">
                After GatewayBot verifies the invite code, the user receives an activation link to
                finish Dashboard account setup.
              </div>
              <div className="mt-1 text-xs text-gray-500">
                Do not send this to Keeper. Invite codes are for GatewayBot platform admission, not
                project pairing.
              </div>
            </div>
            <button
              type="button"
              onClick={() => void copyInviteCommand(createdCode.code)}
              className={`inline-flex cursor-pointer items-center gap-2 rounded-md border px-3 py-2 text-sm font-medium transition-colors ${
                copiedCommandCode === createdCode.code
                  ? "border-emerald-300 bg-emerald-50 text-emerald-700"
                  : "border-gray-300 bg-white text-gray-700 hover:bg-gray-50"
              }`}
            >
              {copiedCommandCode === createdCode.code ? "Copied" : "Copy Command"}
            </button>
          </div>
          <div className="mt-3 text-sm text-gray-600">
            {copiedCommandCode === createdCode.code && "Invite command copied."}
            {copyErrorCode === createdCode.code && "Failed to copy. Please copy the full command manually."}
          </div>
          <div className="mt-3 text-xs uppercase tracking-wide text-gray-500">Raw One-Time Code</div>
          <div className="mt-1 font-mono text-lg font-semibold tracking-widest text-gray-900">
            {createdCode.code}
          </div>
          <div className="mt-2 text-sm text-gray-600">
            Expires at {new Date(createdCode.expires_at).toLocaleString()}
          </div>
        </div>
      )}

      {/* Codes table */}
      {isPending ? (
        <div className="text-gray-500 text-sm">Loading codes...</div>
      ) : error ? (
        <div className="text-red-600 text-sm">Failed to load invite codes.</div>
      ) : codes.length === 0 ? (
        <div className="text-gray-500 text-sm">No invite codes yet.</div>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-sm bg-white border rounded-lg overflow-hidden">
            <thead className="bg-gray-50 border-b">
              <tr>
                <th className="text-left px-4 py-3 font-medium text-gray-700">Code</th>
                <th className="text-left px-4 py-3 font-medium text-gray-700">Status</th>
                <th className="text-left px-4 py-3 font-medium text-gray-700">Expires</th>
                <th className="text-left px-4 py-3 font-medium text-gray-700">Used by</th>
                <th className="text-left px-4 py-3 font-medium text-gray-700">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {codes.map((code) => (
                <tr key={code.code} className="hover:bg-gray-50">
                  <td className="px-4 py-3 font-mono font-bold tracking-wider">
                    {code.code}
                  </td>
                  <td className="px-4 py-3">
                    <InviteStatusBadge status={code.status} />
                  </td>
                  <td className="px-4 py-3 text-gray-600">
                    {new Date(code.expires_at).toLocaleString()}
                  </td>
                  <td className="px-4 py-3 font-mono text-xs text-gray-600">
                    {code.used_by ?? <span className="text-gray-400">--</span>}
                  </td>
                  <td className="px-4 py-3">
                    {code.status === "active" ? (
                      <div className="space-y-1">
                        <button
                          type="button"
                          onClick={() => void copyInviteCommand(code.code)}
                          className={`inline-flex rounded-md border px-3 py-1.5 text-xs font-medium transition-colors ${
                            copiedCommandCode === code.code
                              ? "border-emerald-300 bg-emerald-50 text-emerald-700"
                              : "border-gray-300 bg-white text-gray-700 hover:bg-gray-50"
                          }`}
                        >
                          {copiedCommandCode === code.code ? "Copied" : "Copy Command"}
                        </button>
                        <div className="text-[11px] text-gray-500">
                          Share with the user to send to GatewayBot.
                        </div>
                        {copyErrorCode === code.code && (
                          <div className="text-[11px] text-red-600">
                            Failed to copy. Please copy the full command manually.
                          </div>
                        )}
                      </div>
                    ) : (
                      <span className="text-gray-400 text-xs">--</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

// ============================================================================
// Small components
// ============================================================================

function RoleBadge({ role }: { role: "pm" | "admin" }) {
  return (
    <span
      className={`px-2 py-0.5 rounded text-xs font-medium ${
        role === "admin"
          ? "bg-purple-100 text-purple-800"
          : "bg-blue-100 text-blue-800"
      }`}
    >
      {role.toUpperCase()}
    </span>
  );
}

function InviteStatusBadge({ status }: { status: "active" | "used" | "expired" }) {
  const colors = {
    active: "bg-green-100 text-green-800",
    used: "bg-gray-100 text-gray-600",
    expired: "bg-red-100 text-red-700",
  };
  return (
    <span className={`px-2 py-0.5 rounded text-xs font-medium ${colors[status]}`}>
      {status}
    </span>
  );
}

function FeishuBindingModal({
  user,
  onClose,
}: {
  user: AuthorizedUser;
  onClose: () => void;
}) {
  const queryClient = useQueryClient();
  const [feishuUserId, setFeishuUserId] = useState(user.feishu_user_id ?? "");
  const [error, setError] = useState("");
  const [success, setSuccess] = useState(false);

  const updateBinding = useMutation({
    mutationFn: () =>
      adminApi.updateFeishuBinding(user.username, {
        feishu_user_id: feishuUserId.trim() || null,
      }),
    onSuccess: async () => {
      setSuccess(true);
      setError("");
      await queryClient.invalidateQueries({ queryKey: ["admin", "users"] });
    },
    onError: (err) => {
      setError(err instanceof ApiError ? err.message : "Failed to update Feishu binding");
    },
  });

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    updateBinding.mutate();
  }

  return (
    <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50 px-4">
      <div className="bg-white rounded-lg shadow-xl w-full max-w-md p-6">
        <h2 className="text-base font-semibold text-gray-900 mb-1">Bind Feishu User</h2>
        <p className="text-sm text-gray-500 mb-4">
          Update the Feishu user ID for{" "}
          <span className="font-mono font-medium">{user.username}</span>.
        </p>
        <div className="mb-4 rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900">
          Use this only as an admin override when the normal activation flow cannot complete the
          binding. Preferred default: let the user finish activation and use the existing-account
          option when appropriate.
        </div>

        {success && (
          <div className="mb-4 px-3 py-2 bg-green-50 text-green-700 text-sm rounded border border-green-200">
            Feishu binding updated.
          </div>
        )}
        {error && (
          <div className="mb-4 px-3 py-2 bg-red-50 text-red-700 text-sm rounded border border-red-200">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-3">
          <input
            type="text"
            placeholder="ou_xxxxxxxxxxxxx"
            value={feishuUserId}
            onChange={(e) => setFeishuUserId(e.target.value)}
            autoFocus
            className="w-full px-3 py-2 border border-gray-300 rounded-md text-sm font-mono focus:outline-none focus:ring-2 focus:ring-blue-500"
          />
          <p className="text-xs text-gray-500">
            Leave empty to clear the binding. Manual binding changes the external Feishu identity
            linked to this platform account, but it does not replace the normal activation flow.
          </p>
          <div className="flex gap-3 pt-1">
            <button
              type="submit"
              disabled={updateBinding.isPending}
              className="flex-1 bg-blue-600 hover:bg-blue-700 disabled:bg-blue-400 text-white text-sm font-medium py-2 rounded-md transition-colors"
            >
              {updateBinding.isPending ? "Saving..." : "Save Binding"}
            </button>
            <button
              type="button"
              onClick={onClose}
              className="px-4 py-2 text-sm text-gray-600 border border-gray-300 rounded-md hover:bg-gray-50 transition-colors"
            >
              Cancel
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

// ============================================================================
// Reset Password Modal
// ============================================================================

function ResetPasswordModal({
  user,
  onClose,
}: {
  user: AuthorizedUser;
  onClose: () => void;
}) {
  const [newPassword, setNewPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState("");
  const [success, setSuccess] = useState(false);

  const reset = useMutation({
    mutationFn: () =>
      adminApi.resetPassword(user.username, { new_password: newPassword }),
    onSuccess: () => setSuccess(true),
    onError: (err) => {
      setError(err instanceof ApiError ? err.message : "Failed to reset password");
    },
  });

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    if (newPassword.length < 8) {
      setError("Password must be at least 8 characters");
      return;
    }
    if (newPassword !== confirm) {
      setError("Passwords do not match");
      return;
    }
    reset.mutate();
  }

  return (
    <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50 px-4">
      <div className="bg-white rounded-lg shadow-xl w-full max-w-sm p-6">
        <h2 className="text-base font-semibold text-gray-900 mb-1">Reset Password</h2>
        <p className="text-sm text-gray-500 mb-4">
          Set a new password for{" "}
          <span className="font-mono font-medium">{user.username}</span>
        </p>

        {success ? (
          <div className="mb-4 px-3 py-2 bg-green-50 text-green-700 text-sm rounded border border-green-200">
            Password reset successfully. Share the new password with the user through your secure channel.
          </div>
        ) : (
          <>
            {error && (
              <div className="mb-4 px-3 py-2 bg-red-50 text-red-700 text-sm rounded border border-red-200">
                {error}
              </div>
            )}
            <form onSubmit={handleSubmit} className="space-y-3">
              <input
                type="password"
                placeholder="New password (min 8 chars)"
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                required
                autoFocus
                className="w-full px-3 py-2 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
              />
              <input
                type="password"
                placeholder="Confirm new password"
                value={confirm}
                onChange={(e) => setConfirm(e.target.value)}
                required
                className="w-full px-3 py-2 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
              />
              <div className="flex gap-3 pt-1">
                <button
                  type="submit"
                  disabled={reset.isPending}
                  className="flex-1 bg-amber-600 hover:bg-amber-700 disabled:bg-amber-400 text-white text-sm font-medium py-2 rounded-md transition-colors"
                >
                  {reset.isPending ? "Resetting..." : "Reset Password"}
                </button>
                <button
                  type="button"
                  onClick={onClose}
                  className="px-4 py-2 text-sm text-gray-600 border border-gray-300 rounded-md hover:bg-gray-50 transition-colors"
                >
                  Cancel
                </button>
              </div>
            </form>
          </>
        )}

        {success && (
          <button
            onClick={onClose}
            className="w-full mt-3 px-4 py-2 text-sm text-gray-700 border border-gray-300 rounded-md hover:bg-gray-50 transition-colors"
          >
            Close
          </button>
        )}
      </div>
    </div>
  );
}
