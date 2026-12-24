import { FORWARDED_RESPONSE_HEADER_NAMES } from "./forwarded-response-headers.mjs";

export const MAX_PROXY_BODY_BYTES = 6 * 1024 * 1024;

export class ProxyInputError extends Error {}

/** Reject decoded and still-encoded traversal rather than trying to repair it. */
export function canonicalProxyPath(path: string[]): string {
  if (!path.length || path.length > 16) {
    throw new ProxyInputError("Invalid upstream path.");
  }
  const validSegments = path.map((segment) => {
    if (
      !segment ||
      segment === "." ||
      segment === ".." ||
      segment.includes("%") ||
      segment.includes("/") ||
      segment.includes("\\") ||
      /[\u0000-\u001f]/.test(segment)
    ) {
      throw new ProxyInputError("Invalid upstream path.");
    }
    return encodeURIComponent(segment);
  });
  return validSegments.join("/");
}

/** Accept only an edge-overwritten client IP; never browser-supplied chains. */
export function parseEdgeClientIp(
  headerValue: string | null,
  headerName: string | undefined,
): string | null {
  if (!headerName) return null;
  const value = headerValue?.split(",", 1)[0].trim() ?? "";
  if (!value || value.length > 45 || !/^[0-9a-fA-F:.]+$/.test(value)) return null;
  return value;
}

/** Forward only an exact http/https proto from the trusted edge. */
export function trustedForwardedProto(headerValue: string | null): "http" | "https" | null {
  if (headerValue === "https" || headerValue === "http") return headerValue;
  return null;
}

export async function limitedRequestBody(req: Request): Promise<ArrayBuffer | undefined> {
  const contentLength = Number(req.headers.get("content-length") || 0);
  if (!Number.isFinite(contentLength) || contentLength > MAX_PROXY_BODY_BYTES) {
    throw new ProxyInputError("Request body too large.");
  }
  if (!req.body) return undefined;
  const reader = req.body.getReader();
  const chunks: Uint8Array[] = [];
  let total = 0;
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    total += value.byteLength;
    if (total > MAX_PROXY_BODY_BYTES) {
      await reader.cancel();
      throw new ProxyInputError("Request body too large.");
    }
    chunks.push(value);
  }
  const body = new Uint8Array(total);
  let offset = 0;
  for (const chunk of chunks) {
    body.set(chunk, offset);
    offset += chunk.byteLength;
  }
  return body.buffer;
}

export function forwardedResponseHeaders(upstream: Response): Headers {
  const headers = new Headers();
  for (const name of FORWARDED_RESPONSE_HEADER_NAMES) {
    const value = upstream.headers.get(name);
    if (value) headers.set(name, value);
  }
  return headers;
}
