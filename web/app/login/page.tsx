import { redirect } from "next/navigation";

import { LoginForm } from "@/components/auth-form";
import { Alert } from "@/components/ui/alert";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { getSession } from "@/lib/dal";
import { safeNext } from "@/lib/format";

export const metadata = { title: "Вход" };

type Search = Promise<Record<string, string | string[] | undefined>>;

export default async function LoginPage({ searchParams }: { searchParams: Search }) {
  const sp = await searchParams;
  const next = safeNext(Array.isArray(sp.next) ? sp.next[0] : sp.next);
  const { session } = await getSession();
  if (session) redirect("/my-courses");
  return (
    <Card className="mx-auto max-w-md">
      <CardHeader>
        <CardTitle className="text-2xl">Вход</CardTitle>
      </CardHeader>
      <CardContent className="space-y-4">
        {sp.expired && <Alert variant="info">Сессия истекла. Войдите снова.</Alert>}
        <LoginForm next={next} />
      </CardContent>
    </Card>
  );
}
