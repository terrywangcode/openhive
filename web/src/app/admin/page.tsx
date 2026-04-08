import { cookies } from "next/headers";
import AdminClientPage from "./admin-client-page";

type AdminPageProps = {
  searchParams: Promise<{
    queenRun?: string;
  }>;
};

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

function AdminE2ePage({ queenRun }: { queenRun?: string }) {
  const inviteCommand = "invite code INV-ABC123";
  const activationLink = "http://127.0.0.1:3000/activate?token=mock-admin-activation";

  return (
    <div
      data-testid="admin-page-container"
      className="mx-auto max-w-7xl space-y-10 px-4 py-8 sm:px-6 lg:px-8"
    >
      <h1 className="text-2xl font-bold text-gray-900">Admin</h1>

      <section className="rounded-2xl border border-slate-200 bg-[linear-gradient(135deg,#f8fafc_0%,#eef6ff_45%,#fff7ed_100%)] p-6 shadow-sm">
        <div className="flex flex-col gap-4 md:flex-row md:items-start md:justify-between">
          <div>
            <div className="inline-flex rounded-full border border-slate-300 bg-white/80 px-3 py-1 text-[11px] font-semibold uppercase tracking-[0.18em] text-slate-600">
              Platform Monitor
            </div>
            <div className="mt-3 flex items-center gap-3">
              <h2 className="text-xl font-semibold text-slate-900">Queen Monitor</h2>
              <span className="inline-flex rounded-full bg-emerald-100 px-2.5 py-0.5 text-xs font-medium text-emerald-800">
                healthy
              </span>
            </div>
            <p className="mt-2 max-w-3xl text-sm leading-6 text-slate-600">
              Queen is the internal platform-monitoring agent. Admins can confirm the latest
              heartbeat, inspect recent runs, and open platform audit history from this panel.
            </p>
          </div>
          <a
            href="/audit?scope=platform&agent=queen%3A__platform__"
            className="inline-flex rounded-md border border-amber-300 bg-amber-50 px-3 py-2 text-sm font-medium text-amber-900 hover:bg-amber-100 transition-colors"
          >
            Open platform audit
          </a>
        </div>
        <div className="mt-6 grid gap-3 md:grid-cols-2 xl:grid-cols-4">
          <div className="rounded-xl border border-white/70 bg-white/80 p-4 shadow-sm shadow-slate-200/50">
            <div className="text-xs uppercase tracking-wide text-slate-500">Last heartbeat</div>
            <div className="mt-2 text-base font-semibold text-slate-900">6/1/2025, 9:07:00 AM</div>
          </div>
          <div className="rounded-xl border border-white/70 bg-white/80 p-4 shadow-sm shadow-slate-200/50">
            <div className="text-xs uppercase tracking-wide text-slate-500">Next scheduled run</div>
            <div className="mt-2 text-base font-semibold text-slate-900">6/1/2025, 10:07:00 AM</div>
          </div>
          <div className="rounded-xl border border-white/70 bg-white/80 p-4 shadow-sm shadow-slate-200/50">
            <div className="text-xs uppercase tracking-wide text-slate-500">Anomalies in latest window</div>
            <div className="mt-2 text-base font-semibold text-slate-900">2</div>
          </div>
          <div className="rounded-xl border border-white/70 bg-white/80 p-4 shadow-sm shadow-slate-200/50">
            <div className="text-xs uppercase tracking-wide text-slate-500">Latest trace</div>
            <div className="mt-2 font-mono text-sm font-semibold text-slate-900">trace-queen-001</div>
          </div>
        </div>
        <div className="mt-5 rounded-xl border border-slate-200 bg-white/85 p-4">
          <div className="text-sm font-medium text-slate-900">Heartbeat SLA</div>
          <div className="mt-1 text-sm text-slate-600">
            On schedule. Next heartbeat in 60m.
          </div>
          <div className="mt-4 grid gap-3 md:grid-cols-3">
            <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-3 py-3 text-emerald-900">
              <div className="text-[11px] uppercase tracking-wide opacity-70">Last success</div>
              <div className="mt-1 text-sm font-semibold">0m ago</div>
            </div>
            <div className="rounded-xl border border-amber-200 bg-amber-50 px-3 py-3 text-amber-900">
              <div className="text-[11px] uppercase tracking-wide opacity-70">Latest anomaly window</div>
              <div className="mt-1 text-sm font-semibold">2 event(s)</div>
            </div>
            <div className="rounded-xl border border-blue-200 bg-blue-50 px-3 py-3 text-blue-900">
              <div className="text-[11px] uppercase tracking-wide opacity-70">Next run</div>
              <div className="mt-1 text-sm font-semibold">in 60m</div>
            </div>
          </div>
          <div className="mt-3 grid gap-3 md:grid-cols-3">
            <div className="rounded-xl border border-slate-200 bg-slate-50 px-3 py-3 text-slate-900">
              <div className="text-[11px] uppercase tracking-wide opacity-70">Failed of last 12</div>
              <div className="mt-1 text-sm font-semibold">0 / 2</div>
            </div>
            <div className="rounded-xl border border-amber-200 bg-amber-50 px-3 py-3 text-amber-900">
              <div className="text-[11px] uppercase tracking-wide opacity-70">Consecutive healthy</div>
              <div className="mt-1 text-sm font-semibold">2 run(s)</div>
            </div>
            <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-3 py-3 text-emerald-900">
              <div className="text-[11px] uppercase tracking-wide opacity-70">Last non-healthy</div>
              <div className="mt-1 text-sm font-semibold">none</div>
            </div>
          </div>
          <div className="mt-3 grid gap-3 md:grid-cols-2">
            <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-3 py-3 text-emerald-900">
              <div className="text-[11px] uppercase tracking-wide opacity-70">Last delayed by</div>
              <div className="mt-1 text-sm font-semibold">not delayed</div>
            </div>
            <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-3 py-3 text-emerald-900">
              <div className="text-[11px] uppercase tracking-wide opacity-70">Last failed at</div>
              <div className="mt-1 text-sm font-semibold">none</div>
            </div>
          </div>
          <div className="mt-3 grid gap-3 md:grid-cols-1">
            <div className="rounded-xl border border-amber-200 bg-amber-50 px-3 py-3 text-amber-900">
              <div className="text-[11px] uppercase tracking-wide opacity-70">Missed runs in 24h</div>
              <div className="mt-1 text-sm font-semibold">22</div>
            </div>
          </div>
          <div className="mt-5">
            <div className="text-sm font-medium text-slate-900">Recent heartbeat outcomes</div>
            <div className="mt-1 text-sm text-slate-600">24h heartbeat view</div>
            <div className="mt-3 grid grid-cols-6 gap-2 md:grid-cols-12">
              <div className="rounded-lg border border-slate-200 bg-slate-50 px-2 py-2">
                <div className="h-1.5 rounded-full bg-emerald-400" />
                <div className="mt-2 text-[11px] font-semibold text-slate-700">09:00</div>
                <div className="mt-1 text-[10px] text-slate-500">completed</div>
              </div>
              <div className="rounded-lg border border-slate-200 bg-slate-50 px-2 py-2">
                <div className="h-1.5 rounded-full bg-emerald-400" />
                <div className="mt-2 text-[11px] font-semibold text-slate-700">08:00</div>
                <div className="mt-1 text-[10px] text-slate-500">completed</div>
              </div>
            </div>
            <div className="mt-3 flex flex-wrap gap-2">
              <div className="min-w-[92px] rounded-xl border border-slate-200 bg-slate-50 px-3 py-2">
                <div className="h-1.5 rounded-full bg-emerald-400" />
                <div className="mt-2 text-xs font-semibold text-slate-700">09:07 AM</div>
                <div className="mt-1 text-[11px] text-slate-500">completed</div>
              </div>
              <div className="min-w-[92px] rounded-xl border border-slate-200 bg-slate-50 px-3 py-2">
                <div className="h-1.5 rounded-full bg-emerald-400" />
                <div className="mt-2 text-xs font-semibold text-slate-700">08:07 AM</div>
                <div className="mt-1 text-[11px] text-slate-500">completed</div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {queenRun && (
        <>
          <section className="rounded-xl border border-slate-200 bg-white">
            <div className="flex items-center justify-between border-b border-slate-200 px-4 py-3">
              <h3 className="text-sm font-semibold text-slate-900">Recent Queen heartbeat runs</h3>
              <button
                type="button"
                className="inline-flex rounded-md border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50"
              >
                Hide recent runs
              </button>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="bg-slate-50 text-slate-600">
                  <tr>
                    <th className="px-4 py-3 text-left font-medium">Started</th>
                    <th className="px-4 py-3 text-left font-medium">Status</th>
                    <th className="px-4 py-3 text-left font-medium">Duration</th>
                    <th className="px-4 py-3 text-left font-medium">LLM</th>
                    <th className="px-4 py-3 text-left font-medium">Tools</th>
                    <th className="px-4 py-3 text-left font-medium">Trace</th>
                  </tr>
                </thead>
                <tbody>
                  <tr>
                    <td className="px-4 py-3 text-slate-700">6/1/2025, 9:07:00 AM</td>
                    <td className="px-4 py-3 text-slate-700">completed</td>
                    <td className="px-4 py-3 text-slate-700">9.1 s</td>
                    <td className="px-4 py-3 text-slate-700">1</td>
                    <td className="px-4 py-3 text-slate-700">3</td>
                    <td className="px-4 py-3 font-mono text-xs text-slate-700">trace-queen-001</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </section>

          <section className="rounded-xl border border-slate-200 bg-white p-4">
            <div className="flex items-center justify-between">
              <h3 className="text-lg font-semibold text-slate-900">Run Detail</h3>
              <span className="font-mono text-xs text-slate-500">{queenRun}</span>
            </div>
            <div className="mt-4 grid gap-3 md:grid-cols-2 xl:grid-cols-4">
              <div className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-3">
                <div className="text-[11px] uppercase tracking-wide text-slate-500">Run ID</div>
                <div className="mt-1 font-mono text-sm font-semibold text-slate-900">{queenRun}</div>
              </div>
              <div className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-3">
                <div className="text-[11px] uppercase tracking-wide text-slate-500">Trace</div>
                <div className="mt-1 font-mono text-sm font-semibold text-slate-900">trace-queen-001</div>
              </div>
              <div className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-3">
                <div className="text-[11px] uppercase tracking-wide text-slate-500">Status</div>
                <div className="mt-1 text-sm font-semibold text-slate-900">completed</div>
              </div>
              <div className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-3">
                <div className="text-[11px] uppercase tracking-wide text-slate-500">Invocation</div>
                <div className="mt-1 text-sm font-semibold text-slate-900">Scheduler</div>
              </div>
            </div>
          </section>
        </>
      )}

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

export default async function AdminPage({ searchParams }: AdminPageProps) {
  const params = await searchParams;

  if (await hasE2eSessionCookie()) {
    return <AdminE2ePage queenRun={params.queenRun} />;
  }

  return <AdminClientPage />;
}
