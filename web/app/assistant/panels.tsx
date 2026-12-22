"use client";

import Link from "next/link";
import { useState, useTransition } from "react";

import { askAction, recommendAction, searchAction, type Recommendation, type Source } from "@/app/actions/ai";
import { Alert, FieldMessage } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";

function Busy({ pending, text }: { pending: boolean; text: string }) {
  return pending ? (
    <p role="status" aria-live="polite" className="flex items-center gap-2 text-sm text-muted-foreground">
      <span aria-hidden="true" className="size-4 animate-spin rounded-full border-2 border-primary border-t-transparent" />
      {text}
    </p>
  ) : null;
}

export function RecommendPanel() {
  const [interests, setInterests] = useState("");
  const [items, setItems] = useState<Recommendation[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [fieldError, setFieldError] = useState<string | undefined>();
  const [pending, start] = useTransition();

  function submit(e: React.FormEvent) {
    e.preventDefault();
    const text = interests.trim();
    if (text.length < 3 || text.length > 500) return setFieldError("Опишите интересы: от 3 до 500 знаков");
    setFieldError(undefined);
    setError(null);
    start(async () => {
      const res = await recommendAction(text);
      if (res.ok) setItems(res.data.recommendations);
      else {
        setItems(null);
        setError(res.message);
      }
    });
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Рекомендации</CardTitle>
        <CardDescription>Расскажите, что хотите изучить, - AI подберёт курсы, на которые вы ещё не записаны.</CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={submit} className="space-y-3" noValidate>
          <div className="space-y-1.5">
            <Label htmlFor="interests">Интересы</Label>
            <Textarea
              id="interests"
              value={interests}
              onChange={(e) => setInterests(e.target.value)}
              maxLength={500}
              aria-invalid={fieldError ? true : undefined}
              aria-describedby={fieldError ? "interests-error" : undefined}
              placeholder="Например: хочу работать с данными и разобраться в SQL"
            />
            <FieldMessage id="interests-error" message={fieldError} />
          </div>
          <Button type="submit" disabled={pending}>Подобрать курсы</Button>
          <Busy pending={pending} text="AI подбирает курсы…" />
          {error && <Alert variant="error">{error}</Alert>}
          {items && (
            <ol className="space-y-3">
              {items.map((r) => (
                <li key={r.courseId} className="rounded-md border p-3">
                  <Link href={`/courses/${r.courseId}`} className="font-medium hover:underline">{r.title}</Link>
                  <p className="text-sm text-muted-foreground">{r.reason}</p>
                </li>
              ))}
            </ol>
          )}
        </form>
      </CardContent>
    </Card>
  );
}

function Sources({ sources }: { sources: Source[] }) {
  return (
    <ul className="flex flex-wrap gap-2">
      {sources.map((s) => (
        <li key={s.courseId}>
          <Link href={`/courses/${s.courseId}`} className="inline-block rounded-full border px-3 py-1 text-sm hover:bg-accent">
            {s.title}
          </Link>
        </li>
      ))}
    </ul>
  );
}

export function AskPanel() {
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState<{ answer: string; sources: Source[] } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [fieldError, setFieldError] = useState<string | undefined>();
  const [pending, start] = useTransition();

  function submit(e: React.FormEvent) {
    e.preventDefault();
    const text = question.trim();
    if (text.length < 3 || text.length > 500) return setFieldError("Вопрос - от 3 до 500 знаков");
    setFieldError(undefined);
    setError(null);
    start(async () => {
      const res = await askAction(text);
      if (res.ok) setAnswer(res.data);
      else {
        setAnswer(null);
        setError(res.message);
      }
    });
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Вопрос по каталогу</CardTitle>
        <CardDescription>Ответ строится только по курсам каталога и содержит ссылки на источники.</CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={submit} className="space-y-3" noValidate>
          <div className="space-y-1.5">
            <Label htmlFor="question">Вопрос</Label>
            <Input
              id="question"
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              maxLength={500}
              aria-invalid={fieldError ? true : undefined}
              aria-describedby={fieldError ? "question-error" : undefined}
              placeholder="Где научиться анализу данных?"
            />
            <FieldMessage id="question-error" message={fieldError} />
          </div>
          <Button type="submit" disabled={pending}>Спросить</Button>
          <Busy pending={pending} text="Ищем ответ в каталоге…" />
          {error && <Alert variant="error">{error}</Alert>}
          {answer && (
            <div className="space-y-2 rounded-md border p-3" aria-live="polite">
              {/* SEC-05: ответ AI выводится как текст */}
              <p className="whitespace-pre-line">{answer.answer}</p>
              {answer.sources.length > 0 && (
                <>
                  <p className="text-sm font-medium">Источники:</p>
                  <Sources sources={answer.sources} />
                </>
              )}
            </div>
          )}
        </form>
      </CardContent>
    </Card>
  );
}

export function SearchPanel() {
  const [q, setQ] = useState("");
  const [hits, setHits] = useState<Source[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [fieldError, setFieldError] = useState<string | undefined>();
  const [pending, start] = useTransition();

  // поиск запускается по кнопке или Enter, а не на каждый символ (UI-05)
  function submit(e: React.FormEvent) {
    e.preventDefault();
    const text = q.trim();
    if (text.length < 2 || text.length > 200) return setFieldError("Запрос - от 2 до 200 знаков");
    setFieldError(undefined);
    setError(null);
    start(async () => {
      const res = await searchAction(text);
      if (res.ok) setHits(res.data);
      else {
        setHits(null);
        setError(res.message);
      }
    });
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Поиск по смыслу</CardTitle>
        <CardDescription>Находит курсы по теме, даже если слова в описании другие.</CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={submit} className="space-y-3" role="search" noValidate>
          <div className="space-y-1.5">
            <Label htmlFor="semantic-q">Запрос</Label>
            <div className="flex gap-2">
              <Input
                id="semantic-q"
                value={q}
                onChange={(e) => setQ(e.target.value)}
                maxLength={200}
                aria-invalid={fieldError ? true : undefined}
                aria-describedby={fieldError ? "semantic-q-error" : undefined}
                placeholder="контейнеры и развёртывание"
              />
              <Button type="submit" disabled={pending}>Найти</Button>
            </div>
            <FieldMessage id="semantic-q-error" message={fieldError} />
          </div>
          <Busy pending={pending} text="Ищем…" />
          {error && <Alert variant="error">{error}</Alert>}
          {hits && hits.length === 0 && <p className="text-sm text-muted-foreground">Ничего не нашлось. Попробуйте описать тему другими словами.</p>}
          {hits && hits.length > 0 && (
            <ol className="space-y-2">
              {hits.map((h) => (
                <li key={h.courseId} className="flex items-center justify-between gap-2 rounded-md border p-2">
                  <Link href={`/courses/${h.courseId}`} className="hover:underline">{h.title}</Link>
                  <span className="text-xs text-muted-foreground">близость {h.score.toFixed(2)}</span>
                </li>
              ))}
            </ol>
          )}
        </form>
      </CardContent>
    </Card>
  );
}
