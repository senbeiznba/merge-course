import "server-only";

import { FRONTEND_ORIGIN } from "@/lib/config";

/** SEC-07: Route Handler, который меняет данные по cookie, сверяет Origin с адресом приложения. */
export function sameOrigin(request: Request): boolean {
  const origin = request.headers.get("origin");
  return origin !== null && origin === FRONTEND_ORIGIN;
}
