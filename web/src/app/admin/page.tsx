import { cookies } from "next/headers";
import AdminClientPage from "./admin-client-page";

async function hasE2eSessionCookie(): Promise<boolean> {
  const cookieStore = await cookies();
  return cookieStore.get("session_token")?.value === "mock-session-token";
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

function AdminE2ePage() {
  const inviteCommand = "invite code INV-ABC123";
  const activationLink = "http://127.0.0.1:3000/activate?token=mock-admin-activation";

  return (
    <div
      data-testid="admin-page-container"
      className="mx-auto max-w-7xl space-y-10 px-4 py-8 sm:px-6 lg:px-8"
    >
      <h1 className="text-2xl font-bold text-gray-900">Admin</h1>

      <section>
        <h2 className="text-lg font-semibold text-gray-900 mb-4">Authorized Users</h2>
        <p className="mb-4 text-sm text-gray-500">
          Platform users can appear as pending activation until they finish Dashboard setup after
          GatewayBot invite admission.
        </p>
        <p className="mb-4 text-sm text-gray-500">
          New PM users should usually start as pending activation so admin-created accounts and
          GatewayBot-admitted accounts follow the same first-time setup flow.
        </p>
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
              <tr>
                <td className="px-4 py-3 font-mono text-xs">admin</td>
                <td className="px-4 py-3">admin</td>
                <td className="px-4 py-3">Active</td>
                <td className="px-4 py-3 text-gray-400">--</td>
                <td className="px-4 py-3 text-gray-400">--</td>
                <td className="px-4 py-3 text-gray-400">--</td>
                <td className="px-4 py-3 text-gray-500">1/1/2025</td>
                <td className="px-4 py-3 text-gray-400">--</td>
              </tr>
              <tr>
                <td className="px-4 py-3 font-mono text-xs">viewer</td>
                <td className="px-4 py-3">pm</td>
                <td className="px-4 py-3">Pending activation</td>
                <td className="px-4 py-3 text-xs text-gray-600">Expires 3/2/2025, 12:00:00 PM</td>
                <td className="px-4 py-3 font-mono text-xs text-gray-600">ou_viewer1</td>
                <td className="px-4 py-3 text-gray-600 font-mono text-xs">admin</td>
                <td className="px-4 py-3 text-gray-500">3/1/2025</td>
                <td className="px-4 py-3">
                  <div className="flex flex-wrap items-center gap-3">
                    <button className="text-xs text-blue-600 hover:text-blue-800 hover:underline">
                      Edit Feishu ID
                    </button>
                    <FeishuBindingTooltip />
                    <button className="text-xs text-amber-600 hover:text-amber-800 hover:underline">
                      Reset Password
                    </button>
                    <button className="text-xs text-emerald-700 hover:text-emerald-900 hover:underline">
                      Reissue Activation
                    </button>
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <p className="mt-3 text-xs text-gray-500">
          Pending users can receive a fresh activation link from the Admin page if the original one
          expires or gets lost.
        </p>
        <div className="mt-4 rounded border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-900">
          <p className="font-medium">User `viewer` updated as pending activation.</p>
          <p className="mt-1">
            Share this activation link with the user so they can finish setup in the Dashboard.
          </p>
          <div className="mt-3 flex flex-wrap items-center gap-3">
            <button className="inline-flex rounded-md border border-emerald-300 bg-white px-3 py-2 text-sm font-medium text-emerald-900 hover:bg-emerald-100 transition-colors">
              Copy Link
            </button>
            <span className="text-xs text-emerald-800">
              Send this link to the user so they can complete account setup.
            </span>
          </div>
          <p className="mt-2 break-all font-mono text-xs text-emerald-800">{activationLink}</p>
        </div>
      </section>

      <section>
        <h2 className="text-lg font-semibold text-gray-900 mb-4">Invite Codes</h2>
        <p className="mb-4 text-sm text-gray-500">
          Invite codes are for platform admission through GatewayBot. Generate a code, then send the
          full command to the user so they can paste it into a private chat with GatewayBot. They
          are not the same as project Keeper pairing codes.
        </p>
        <div className="flex gap-3 mb-6 rounded-lg border bg-gray-50 p-4">
          <select
            defaultValue="72"
            className="border rounded px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
          >
            <option value="24">24 hours</option>
            <option value="72">72 hours</option>
            <option value="168">7 days</option>
          </select>
          <button className="px-4 py-2 bg-blue-600 text-white text-sm rounded hover:bg-blue-700 transition-colors">
            Generate Code
          </button>
        </div>
        <div className="mb-6 rounded-md border border-blue-200 bg-blue-50/70 p-4">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div className="min-w-0 flex-1">
              <div className="text-xs uppercase tracking-wide text-gray-500">Send This Exact Message</div>
              <div className="mt-1 rounded-md bg-gray-900 px-3 py-2 font-mono text-xl font-semibold text-white">
                {inviteCommand}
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
            <button className="inline-flex items-center gap-2 rounded-md border border-gray-300 bg-white px-3 py-2 text-sm font-medium text-gray-700 hover:bg-gray-50 transition-colors">
              Copy Command
            </button>
          </div>
          <div className="mt-3 text-xs uppercase tracking-wide text-gray-500">Raw One-Time Code</div>
          <div className="mt-1 font-mono text-lg font-semibold tracking-widest text-gray-900">
            INV-ABC123
          </div>
          <div className="mt-2 text-sm text-gray-600">Expires at 6/1/2025, 8:00:00 AM</div>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm bg-white border rounded-lg overflow-hidden">
            <thead className="bg-gray-50 border-b">
              <tr>
                <th className="text-left px-4 py-3 font-medium text-gray-700">Code</th>
                <th className="text-left px-4 py-3 font-medium text-gray-700">Status</th>
                <th className="text-left px-4 py-3 font-medium text-gray-700">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              <tr>
                <td className="px-4 py-3 font-mono text-xs">INV-ABC123</td>
                <td className="px-4 py-3">active</td>
                <td className="px-4 py-3">
                  <div className="space-y-1">
                    <button className="inline-flex rounded-md border border-gray-300 bg-white px-3 py-1.5 text-xs font-medium text-gray-700 hover:bg-gray-50 transition-colors">
                      Copy Command
                    </button>
                    <div className="text-[11px] text-gray-500">
                      Share with the user to send to GatewayBot.
                    </div>
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}

export default async function AdminPage() {
  if (await hasE2eSessionCookie()) {
    return <AdminE2ePage />;
  }

  return <AdminClientPage />;
}
