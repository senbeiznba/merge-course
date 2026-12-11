import { API_URL } from "@/lib/config";
import { sameOrigin } from "@/lib/origin";
import { getToken } from "@/lib/session";

/**
 * Видео урока через адрес frontend (VID-04, VID-06). Route Handler проверяет сессию, вызывает
 * API с Authorization: Bearer, передаёт Range и отдаёт ответ потоком. Адрес API и JWT
 * в браузер не попадают. Маршрут исключён из matcher proxy.ts: тело не копируется в память.
 */

const PASS_HEADERS = [
  "content-type",
  "content-length",
  "content-range",
  "accept-ranges",
  "cache-control",
  "x-content-type-options",
  "retry-after",
];

function problem(status: number, title: string, detail: string): Response {
  return Response.json(
    { type: `https://example.com/problems/${status === 401 ? "unauthorized" : "forbidden"}`, title, status, detail },
    { status, headers: { "Content-Type": "application/problem+json", "Cache-Control": "no-store" } },
  );
}

function relay(res: Response): Response {
  const headers = new Headers();
  for (const name of PASS_HEADERS) {
    const value = res.headers.get(name);
    if (value) headers.set(name, value);
  }
  headers.set("X-Content-Type-Options", "nosniff");
  return new Response(res.body, { status: res.status, headers });
}

function lessonId(raw: string): number | null {
  const id = Number.parseInt(raw, 10);
  return Number.isInteger(id) && id > 0 && String(id) === raw ? id : null;
}

export async function GET(request: Request, { params }: { params: Promise<{ id: string }> }) {
  const token = await getToken();
  if (!token) return problem(401, "Unauthorized", "Нужно войти"); // 401, а не редирект
  const id = lessonId((await params).id);
  if (id === null) return new Response(null, { status: 404 });
  const headers: Record<string, string> = { Authorization: `Bearer ${token}` };
  const range = request.headers.get("range");
  if (range) headers.Range = range;
  try {
    const res = await fetch(`${API_URL}/lessons/${id}/video`, { headers, cache: "no-store", signal: request.signal });
    return relay(res);
  } catch {
    return problem(503, "Service Unavailable", "Видео временно недоступно");
  }
}

export async function PUT(request: Request, { params }: { params: Promise<{ id: string }> }) {
  // SEC-07: изменяющий Route Handler сверяет Origin с адресом приложения
  if (!sameOrigin(request)) return problem(403, "Forbidden", "Запрос с чужого сайта отклонён");
  const token = await getToken();
  if (!token) return problem(401, "Unauthorized", "Нужно войти");
  const id = lessonId((await params).id);
  if (id === null) return new Response(null, { status: 404 });
  const headers: Record<string, string> = {
    Authorization: `Bearer ${token}`,
    "Content-Type": "application/octet-stream",
  };
  const length = request.headers.get("content-length");
  if (length) headers["Content-Length"] = length;
  try {
    // тело передаётся в API потоком, целиком в память не читается
    const init: RequestInit & { duplex: "half" } = {
      method: "PUT",
      headers,
      body: request.body,
      duplex: "half",
      cache: "no-store",
    };
    const res = await fetch(`${API_URL}/lessons/${id}/video`, init);
    return relay(res);
  } catch {
    return problem(503, "Service Unavailable", "Не удалось передать файл в API");
  }
}
