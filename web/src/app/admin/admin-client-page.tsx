"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { adminApi, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { useE2eMocks } from "@/lib/e2e-mocks";
import type { AuthorizedUser } from "@/types/api";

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
      <div className="max-w-4xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        <div className="text-gray-500 text-sm">Loading...</div>
      </div>
    );
  }

  return (
    <div className="max-w-4xl mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-10">
      <h1 className="text-2xl font-bold text-gray-900">Admin</h1>
      <UsersSection />
      <InviteCodesSection />
    </div>
  );
}

// ============================================================================
// Users Section
// ============================================================================

function UsersSection() {
  const queryClient = useQueryClient();
  const e2eMocks = useE2eMocks();
  const [formData, setFormData] = useState({ username: "", password: "" });
  const [formError, setFormError] = useState<string | null>(null);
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
    mutationFn: (data: { username: string; password: string; role: "pm" }) => adminApi.addUser(data),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["admin", "users"] });
      setFormData({ username: "", password: "" });
      setFormError(null);
    },
    onError: (err) => {
      setFormError(err instanceof ApiError ? err.message : "Failed to add user");
    },
  });

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!formData.username.trim() || !formData.password.trim()) return;
    addUser.mutate({ ...formData, role: "pm" });
  };

  return (
    <section>
      <h2 className="text-lg font-semibold text-gray-900 mb-4">Authorized Users</h2>

      {/* Add user form */}
      <form
        onSubmit={handleSubmit}
        className="flex gap-3 mb-6 p-4 bg-gray-50 rounded-lg border"
      >
        <input
          type="text"
          placeholder="Username"
          value={formData.username}
          onChange={(e) =>
            setFormData((prev) => ({ ...prev, username: e.target.value }))
          }
          className="flex-1 border rounded px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
        />
        <input
          type="password"
          placeholder="Password"
          value={formData.password}
          onChange={(e) =>
            setFormData((prev) => ({ ...prev, password: e.target.value }))
          }
          className="flex-1 border rounded px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
        />
        <button
          type="submit"
          disabled={addUser.isPending}
          className="px-4 py-2 bg-blue-600 text-white text-sm rounded hover:bg-blue-700 disabled:opacity-60 transition-colors"
        >
          {addUser.isPending ? "Adding..." : "Add User"}
        </button>
      </form>

      {formError && (
        <div className="mb-4 px-3 py-2 bg-red-50 text-red-700 text-sm rounded border border-red-200">
          {formError}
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
                    <div className="flex flex-wrap gap-3">
                      <button
                        onClick={() => setBindingTarget(user)}
                        className="text-xs text-blue-600 hover:text-blue-800 hover:underline"
                      >
                        {user.feishu_user_id ? "Edit Feishu ID" : "Bind Feishu ID"}
                      </button>
                      <button
                        onClick={() => setResetTarget(user)}
                        className="text-xs text-amber-600 hover:text-amber-800 hover:underline"
                      >
                        Reset Password
                      </button>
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
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["admin", "invite-codes"] });
      setCreateError(null);
    },
    onError: (err) => {
      setCreateError(
        err instanceof ApiError ? err.message : "Failed to create invite code",
      );
    },
  });

  return (
    <section>
      <h2 className="text-lg font-semibold text-gray-900 mb-4">Invite Codes</h2>
      <p className="mb-4 text-sm text-gray-500">
        Invite codes are for platform admission through GatewayBot. They are not the same as
        project Keeper pairing codes.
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
            Leave empty to clear the binding.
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
            Password reset successfully.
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
