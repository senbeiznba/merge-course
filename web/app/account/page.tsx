import { logoutAction } from "@/app/actions/auth";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { verifySession } from "@/lib/dal";

export const metadata = { title: "Аккаунт" };

export default async function AccountPage() {
  const { user } = await verifySession();
  return (
    <Card className="mx-auto max-w-lg">
      <CardHeader>
        <CardTitle className="text-2xl">Аккаунт</CardTitle>
      </CardHeader>
      <CardContent className="space-y-4">
        <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-2 text-sm">
          <dt className="text-muted-foreground">Имя</dt>
          <dd>{user.name ?? "-"}</dd>
          <dt className="text-muted-foreground">E-mail</dt>
          <dd>{user.email}</dd>
          <dt className="text-muted-foreground">Роль</dt>
          <dd>{user.role === "admin" ? "Администратор" : "Студент"}</dd>
        </dl>
        <form action={logoutAction}>
          <Button type="submit" variant="outline">Выйти</Button>
        </form>
      </CardContent>
    </Card>
  );
}
