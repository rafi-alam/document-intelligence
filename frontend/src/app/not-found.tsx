import { ButtonLink } from "@/components/button";
import { PageTitle } from "@/components/layout";

export default function NotFound() {
  return (
    <main className="mx-auto flex max-w-xl flex-col items-start gap-5 px-4 py-24">
      <PageTitle>There is no such page</PageTitle>
      <ButtonLink href="/">Go to the overview</ButtonLink>
    </main>
  );
}
