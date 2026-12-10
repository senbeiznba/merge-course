import { API_URL, PUBLIC_WS_URL } from "@/lib/config";
import { sameOrigin } from "@/lib/origin";
import { getToken } from "@/lib/session";

/** RT-02: одноразовый билет для WebSocket. JWT остаётся в httpOnly-cookie и в адрес не попадает. */
export async function POST(request: Request) {
  if (!sameOrigin(request)) return Response.json({ detail: "Запрос с чужого сайта отклонён" }, { status: 403 });
  const token = await getToken();
  if (!token) return Response.json({ detail: "Нужно войти" }, { status: 401 });
  try {
    const res = await fetch(`${API_URL}/ws/ticket`, {
      method: "POST",
      headers: { Authorization: `Bearer ${token}` },
      cache: "no-store",
    });
    if (!res.ok) return Response.json({ detail: "Билет не выдан" }, { status: res.status === 401 ? 401 : 502 });
    const data = (await res.json()) as { ticket: string; expiresIn: number };
    return Response.json({ ticket: data.ticket, wsUrl: PUBLIC_WS_URL }, { headers: { "Cache-Control": "no-store" } });
  } catch {
    return Response.json({ detail: "API недоступен" }, { status: 503 });
  }
}
