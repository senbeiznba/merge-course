import "./globals.css";

import type { Metadata } from "next";
import { headers } from "next/headers";
import Link from "next/link";

import { logoutAction } from "@/app/actions/auth";
import { Button } from "@/components/ui/button";
import { getSession } from "@/lib/dal";

export const metadata: Metadata = {
  title: { default: "Каталог курсов", template: "%s - Каталог курсов" },
  description: "Каталог учебных курсов с видеоуроками, прогрессом и AI-помощником.",
};

export default async function RootLayout({ children }: { children: React.ReactNode }) {
  // headers() делает рендер динамическим: nonce из proxy.ts свой на каждый запрос (SEC-06)
  await headers();
  const { session } = await getSession();
  const user = session?.user;

  return (
    <html lang="ru">
      <body className="min-h-screen flex flex-col">
        <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-2 focus:top-2 focus:z-50 focus:rounded focus:bg-background focus:p-2">
          Перейти к содержимому
        </a>
        <header className="border-b bg-card">
          <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-4 gap-y-2 px-4 py-3">
            <Link href="/" className="text-lg font-bold no-underline">
              Каталог курсов
            </Link>
            <nav aria-label="Основная навигация" className="flex flex-1 flex-wrap items-center gap-x-4 gap-y-1 text-sm">
              <Link href="/courses" className="hover:underline">Курсы</Link>
              {user && <Link href="/my-courses" className="hover:underline">Мои курсы</Link>}
              {user?.role === "student" && <Link href="/favorites" className="hover:underline">Избранное</Link>}
              {user && <Link href="/assistant" className="hover:underline">AI-помощник</Link>}
              {user?.role === "admin" && <Link href="/admin/courses" className="hover:underline">Админка</Link>}
              <Link href="/about" className="hover:underline">О проекте</Link>
            </nav>
            <div className="flex items-center gap-2 text-sm">
              {user ? (
                <>
                  <Link href="/account" className="max-w-[14rem] truncate hover:underline" title={user.email}>
                    {user.name ?? user.email}
                  </Link>
                  <form action={logoutAction}>
                    <Button type="submit" variant="outline" size="sm">Выйти</Button>
                  </form>
                </>
              ) : (
                <>
                  <Button asChild variant="ghost" size="sm"><Link href="/login">Войти</Link></Button>
                  <Button asChild size="sm"><Link href="/register">Регистрация</Link></Button>
                </>
              )}
            </div>
          </div>
        </header>
        <main id="main" className="mx-auto w-full max-w-6xl flex-1 px-4 py-8">
          {children}
        </main>
        <footer className="border-t py-6 text-center text-sm text-muted-foreground">
          Финальный проект курса: Next.js, FastAPI, PostgreSQL
        </footer>
      </body>
    </html>
  );
}
