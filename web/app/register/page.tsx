import { redirect } from "next/navigation";

import { RegisterForm } from "@/components/auth-form";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { getSession } from "@/lib/dal";
import { safeNext } from "@/lib/format";

export const metadata = { title: "Регистрация" };

type Search = Promise<Record<string, string | string[] | undefined>>;

export default async function RegisterPage({ searchParams }: { searchParams: Search }) {
  const sp = await searchParams;
  const next = safeNext(Array.isArray(sp.next) ? sp.next[0] : sp.next);
  const { session } = await getSession();
  if (session) redirect("/my-courses");
  return (
    <Card className="mx-auto max-w-md">
      <CardHeader>
        <CardTitle className="text-2xl">Регистрация</CardTitle>
      </CardHeader>
      <CardContent>
        <RegisterForm next={next} />
      </CardContent>
    </Card>
  );
}
