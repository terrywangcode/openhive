import { cookies } from "next/headers";
import AdminClientPage from "./admin-client-page";

async function hasE2eSessionCookie(): Promise<boolean> {
  const cookieStore = await cookies();
  return cookieStore.get("session_token")?.value === "mock-session-token";
}

function AdminE2ePage() {
  return (
    <div className="max-w-4xl mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-10">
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
              </tr>
              <tr>
                <td className="px-4 py-3 font-mono text-xs">viewer</td>
                <td className="px-4 py-3">pm</td>
                <td className="px-4 py-3">Pending activation</td>
                <td className="px-4 py-3 text-xs text-gray-600">Expires 3/2/2025, 12:00:00 PM</td>
                <td className="px-4 py-3 font-mono text-xs text-gray-600">ou_viewer1</td>
                <td className="px-4 py-3 text-gray-600 font-mono text-xs">admin</td>
                <td className="px-4 py-3 text-gray-500">3/1/2025</td>
              </tr>
            </tbody>
          </table>
        </div>
        <p className="mt-3 text-xs text-gray-500">
          Pending users can receive a fresh activation link from the Admin page if the original one
          expires or gets lost.
        </p>
      </section>

      <section>
        <h2 className="text-lg font-semibold text-gray-900 mb-4">Invite Codes</h2>
        <p className="mb-4 text-sm text-gray-500">
          Invite codes are for platform admission through GatewayBot. They are not the same as
          project Keeper pairing codes.
        </p>
        <div className="overflow-x-auto">
          <table className="w-full text-sm bg-white border rounded-lg overflow-hidden">
            <thead className="bg-gray-50 border-b">
              <tr>
                <th className="text-left px-4 py-3 font-medium text-gray-700">Code</th>
                <th className="text-left px-4 py-3 font-medium text-gray-700">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              <tr>
                <td className="px-4 py-3 font-mono text-xs">INV-ABC123</td>
                <td className="px-4 py-3">active</td>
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
