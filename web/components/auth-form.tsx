"use client";

import Link from "next/link";
import { useActionState } from "react";

import { loginAction, registerAction } from "@/app/actions/auth";
import { Alert, FieldMessage } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import type { FormState } from "@/lib/types";

const initial: FormState = { ok: false };

function Field({
  name,
  label,
  type = "text",
  autoComplete,
  error,
  hint,
  minLength,
  maxLength,
  defaultValue,
}: {
  name: string;
  label: string;
  type?: string;
  autoComplete: string;
  error?: string;
  hint?: string;
  minLength?: number;
  maxLength?: number;
  defaultValue?: string;
}) {
  const errorId = `${name}-error`;
  const hintId = `${name}-hint`;
  return (
    <div className="space-y-1.5">
      <Label htmlFor={name}>{label}</Label>
      <Input
        id={name}
        name={name}
        type={type}
        autoComplete={autoComplete}
        required
        minLength={minLength}
        maxLength={maxLength}
        defaultValue={defaultValue}
        aria-invalid={error ? true : undefined}
        aria-describedby={[error ? errorId : "", hint ? hintId : ""].filter(Boolean).join(" ") || undefined}
      />
      {hint && <p id={hintId} className="text-xs text-muted-foreground">{hint}</p>}
      <FieldMessage id={errorId} message={error} />
    </div>
  );
}

export function LoginForm({ next }: { next: string }) {
  const [state, action, pending] = useActionState(loginAction, initial);
  return (
    <form action={action} className="space-y-4" noValidate>
      <input type="hidden" name="next" value={next} />
      <Field name="email" label="E-mail" type="email" autoComplete="email" defaultValue={state.values?.email} error={state.fieldErrors?.email} />
      <Field name="password" label="Пароль" type="password" autoComplete="current-password" error={state.fieldErrors?.password} />
      {state.message && <Alert variant="error">{state.message}</Alert>}
      <Button type="submit" className="w-full" disabled={pending}>
        {pending ? "Входим…" : "Войти"}
      </Button>
      <p className="text-center text-sm">
        Нет аккаунта? <Link href={`/register?next=${encodeURIComponent(next)}`} className="underline">Зарегистрируйтесь</Link>
      </p>
    </form>
  );
}

export function RegisterForm({ next }: { next: string }) {
  const [state, action, pending] = useActionState(registerAction, initial);
  return (
    <form action={action} className="space-y-4" noValidate>
      <input type="hidden" name="next" value={next} />
      <Field name="name" label="Имя" autoComplete="name" minLength={2} maxLength={100} defaultValue={state.values?.name} error={state.fieldErrors?.name} />
      <Field name="email" label="E-mail" type="email" autoComplete="email" defaultValue={state.values?.email} error={state.fieldErrors?.email} />
      <Field
        name="password"
        label="Пароль"
        type="password"
        autoComplete="new-password"
        minLength={15}
        maxLength={128}
        hint="От 15 до 128 знаков. Удобно взять фразу из нескольких слов."
        error={state.fieldErrors?.password}
      />
      {state.message && <Alert variant="error">{state.message}</Alert>}
      <Button type="submit" className="w-full" disabled={pending}>
        {pending ? "Создаём аккаунт…" : "Зарегистрироваться"}
      </Button>
      <p className="text-center text-sm">
        Уже есть аккаунт? <Link href={`/login?next=${encodeURIComponent(next)}`} className="underline">Войдите</Link>
      </p>
    </form>
  );
}
