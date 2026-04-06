import ActivateClientPage from "./activate-client-page";

type ActivatePageProps = {
  searchParams: Promise<{
    token?: string;
  }>;
};

export default async function ActivatePage({ searchParams }: ActivatePageProps) {
  const params = await searchParams;
  return <ActivateClientPage initialToken={params.token ?? ""} />;
}
