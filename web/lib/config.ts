/** Адреса и настройки. Секретов здесь нет: JWT и ключи живут только на сервере. */

/** Адрес API для сервера Next.js (в Compose - http://api:8000). В браузер не попадает. */
export const API_URL = (process.env.API_URL ?? "http://localhost:8000").replace(/\/$/, "");

/** Адрес WebSocket для браузера, вшивается при сборке (NEXT_PUBLIC_WS_URL). */
export const PUBLIC_WS_URL = process.env.NEXT_PUBLIC_WS_URL ?? "ws://localhost:8000/ws";

/** Адрес API для публичного чтения из браузера (каталог, перечитывание счётчиков). */
export const PUBLIC_API_URL = PUBLIC_WS_URL.replace(/^ws/, "http").replace(/\/ws\/?$/, "");

/** Адрес самого приложения - для проверки Origin в Route Handlers (SEC-07). */
export const FRONTEND_ORIGIN = (process.env.FRONTEND_ORIGIN ?? "http://localhost:3000").replace(/\/$/, "");

export const SESSION_COOKIE = "session";

/** Secure-cookie: браузеры принимают его и на http://localhost; выключать только для отладки по IP. */
export const COOKIE_SECURE = process.env.COOKIE_SECURE !== "false";

export const MAX_VIDEO_MB = Number(process.env.NEXT_PUBLIC_MAX_VIDEO_MB ?? "50");
