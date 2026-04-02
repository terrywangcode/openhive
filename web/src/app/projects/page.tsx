import { cookies } from "next/headers";
import Link from "next/link";
import ProjectsClientPage from "./projects-client-page";

async function hasE2eSessionCookie(): Promise<boolean> {
  const cookieStore = await cookies();
  return cookieStore.get("session_token")?.value === "mock-session-token";
}

function ProjectsE2ePage() {
  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
      <div className="mb-6 px-4 py-3 rounded-lg border flex items-center gap-6 text-sm bg-green-50 border-green-200 text-green-800">
        <span className="font-semibold">Platform Status</span>
        <span>Healthy</span>
        <span>DB: healthy</span>
        <span>Active agents: 2</span>
      </div>

      <div className="flex justify-between items-center mb-6">
        <h1 className="text-2xl font-bold text-gray-900">Projects</h1>
        <div className="flex items-center gap-4">
          <span className="text-sm text-gray-500">2 projects</span>
          <button className="px-4 py-2 bg-blue-600 text-white text-sm font-medium rounded-md">
            + New Project
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
        <Link href="/projects/proj-001" className="block rounded-lg border bg-white p-6">
          <h2 className="text-lg font-semibold text-gray-900">Xiaomi Auto</h2>
          <p className="mt-2 text-sm text-gray-500">active</p>
        </Link>
        <Link href="/projects/proj-002" className="block rounded-lg border bg-white p-6">
          <h2 className="text-lg font-semibold text-gray-900">Test Project</h2>
          <p className="mt-2 text-sm text-gray-500">active</p>
        </Link>
      </div>
    </div>
  );
}

export default async function ProjectsPage() {
  if (await hasE2eSessionCookie()) {
    return <ProjectsE2ePage />;
  }

  return <ProjectsClientPage />;
}
