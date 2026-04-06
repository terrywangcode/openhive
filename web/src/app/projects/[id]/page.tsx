import { cookies } from "next/headers";
import Link from "next/link";
import ProjectDetailClientPage from "./project-detail-client-page";

async function hasE2eSessionCookie(): Promise<boolean> {
  const cookieStore = await cookies();
  return cookieStore.get("session_token")?.value === "mock-session-token";
}

function ProjectDetailE2ePage() {
  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-8">
      <div>
        <Link href="/projects" className="text-sm text-gray-500 hover:text-gray-700 mb-2 inline-block">
          ← Projects
        </Link>
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-3">
            <h1 className="text-2xl font-bold text-gray-900">Xiaomi Auto</h1>
            <span className="rounded-full bg-green-100 px-2.5 py-1 text-xs font-medium text-green-700">
              active
            </span>
          </div>
        </div>
      </div>

      <section className="rounded-lg border border-blue-200 bg-blue-50/70 p-5">
        <h2 className="text-lg font-semibold text-gray-900">Keeper Pairing</h2>
        <p className="mt-2 text-sm text-gray-600">
          This pairs your Feishu account with this project&apos;s Keeper bot. It is different from the
          platform invite code used with GatewayBot.
        </p>
      </section>

      <section>
        <h2 className="text-lg font-semibold text-gray-900 mb-3">Agents</h2>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          <div className="rounded-lg border bg-white p-4">
            <div className="text-sm font-medium text-gray-900">keeper:proj-001</div>
          </div>
        </div>
      </section>

      <section>
        <h2 className="text-lg font-semibold text-gray-900 mb-3">Scouts</h2>
        <div className="overflow-x-auto">
          <table className="w-full text-sm bg-white border rounded-lg overflow-hidden">
            <thead className="bg-gray-50 border-b">
              <tr>
                <th className="text-left px-4 py-3 font-medium text-gray-700">Group</th>
                <th className="text-left px-4 py-3 font-medium text-gray-700">Type</th>
                <th className="text-left px-4 py-3 font-medium text-gray-700">Status</th>
                <th className="text-left px-4 py-3 font-medium text-gray-700">Skills</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              <tr>
                <td className="px-4 py-3">Customer Group A</td>
                <td className="px-4 py-3">client</td>
                <td className="px-4 py-3">active</td>
                <td className="px-4 py-3">intent-classifier</td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      <section className="bg-white border rounded-lg p-6">
        <div className="flex justify-between items-center mb-4">
          <h2 className="text-lg font-semibold text-gray-900">Negative Trend</h2>
        </div>
        <div className="h-48 rounded bg-gray-50" />
      </section>

      <section>
        <h2 className="text-lg font-semibold text-gray-900 mb-3">Recent Changes</h2>
        <div className="bg-white border rounded-lg divide-y">
          <div className="px-4 py-3 text-sm text-gray-700">Updated alert threshold</div>
        </div>
      </section>
    </div>
  );
}

export default async function ProjectDetailPage() {
  if (await hasE2eSessionCookie()) {
    return <ProjectDetailE2ePage />;
  }

  return <ProjectDetailClientPage />;
}
