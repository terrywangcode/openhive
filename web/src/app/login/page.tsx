import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import LoginClientPage from "./login-client-page";

type LoginPageProps = {
  searchParams: Promise<{
    username?: string;
    password?: string;
  }>;
};

export default async function LoginPage({ searchParams }: LoginPageProps) {
  const params = await searchParams;
  const cookieStore = await cookies();
  const hasMockSession = cookieStore.get("session_token")?.value === "mock-session-token";
  const submittedUsername = params.username?.trim();
  const submittedPassword = params.password ?? "";

  if (hasMockSession && submittedUsername === "admin" && submittedPassword === "password") {
    redirect("/projects");
  }

  const initialError =
    submittedUsername !== undefined && submittedPassword !== "" && !hasMockSession
      ? "Invalid username or password"
      : "";

  return <LoginClientPage initialError={initialError} />;
}
