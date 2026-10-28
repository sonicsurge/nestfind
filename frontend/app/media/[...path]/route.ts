import { NextResponse } from "next/server";

import { API_ORIGIN } from "@/lib/api";
import {
  canonicalProxyPath,
  forwardedResponseHeaders,
  ProxyInputError,
} from "@/lib/proxy-security";

type Ctx = { params: Promise<{ path: string[] }> };

async function proxy(req: Request, ctx: Ctx): Promise<Response> {
  const { path } = await ctx.params;
  const incoming = new URL(req.url);
  let targetPath: string;
  try {
    targetPath = canonicalProxyPath(path);
  } catch (error) {
    const detail = error instanceof ProxyInputError ? error.message : "Invalid media path.";
    return NextResponse.json({ detail }, { status: 400 });
  }
  const upstream = await fetch(`${API_ORIGIN}/media/${targetPath}${incoming.search}`, {
    method: "GET",
    headers: { Accept: req.headers.get("Accept") ?? "*/*" },
    redirect: "manual",
  });
  return new Response(upstream.body, {
    status: upstream.status,
    statusText: upstream.statusText,
    headers: forwardedResponseHeaders(upstream),
  });
}

export const GET = proxy;
