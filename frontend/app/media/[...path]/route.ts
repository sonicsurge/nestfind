import { API_ORIGIN } from "@/lib/api";

type Ctx = { params: Promise<{ path: string[] }> };

async function proxy(req: Request, ctx: Ctx): Promise<Response> {
  const { path } = await ctx.params;
  const incoming = new URL(req.url);
  const target = `${API_ORIGIN}/media/${path.join("/")}${incoming.search}`;

  const upstream = await fetch(target, {
    method: "GET",
    headers: { Accept: req.headers.get("Accept") ?? "*/*" },
    redirect: "manual",
  });

  const outHeaders = new Headers(upstream.headers);
  outHeaders.delete("transfer-encoding");
  outHeaders.delete("connection");

  return new Response(upstream.body, {
    status: upstream.status,
    statusText: upstream.statusText,
    headers: outHeaders,
  });
}

export const GET = proxy;
