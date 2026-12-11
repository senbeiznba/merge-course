import Link from "next/link";

import { Button } from "@/components/ui/button";

export default function NotFound() {
  return (
    <div className="mx-auto max-w-lg py-12 text-center">
      <h1 className="text-3xl font-bold">Страница не найдена</h1>
      <p className="mt-2 text-muted-foreground">Возможно, курс или урок удалён, или адрес набран с ошибкой.</p>
      <Button asChild className="mt-6">
        <Link href="/courses">Перейти в каталог</Link>
      </Button>
    </div>
  );
}
