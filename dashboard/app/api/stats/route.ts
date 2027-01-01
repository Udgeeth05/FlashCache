import { NextResponse } from "next/server";
import { createHmac } from "node:crypto";
export const runtime = "nodejs";
export const dynamic = "force-dynamic";
export async function GET() {
  const base = process.env.FLASHCACHE_API_URL, token = process.env.FLASHCACHE_READ_TOKEN, secret = process.env.FLASHCACHE_HMAC_SECRET;
  const tenant = process.env.FLASHCACHE_TENANT_ID || "demo", namespace = process.env.FLASHCACHE_NAMESPACE || "production";
  if (!base || !token || !secret) return NextResponse.json({error:"Missing server environment configuration."},{status:503});
  const signature = createHmac("sha256", secret).update(`GET:/stats:${tenant}:${namespace}`,"utf8").digest("hex");
  try {
    const r = await fetch(`${base.replace(/\/$/,"")}/stats`, {headers:{Authorization:`Bearer ${token}`,"X-Signature":signature,"X-Tenant-ID":tenant,"X-Namespace":namespace},cache:"no-store"});
    return NextResponse.json(await r.json(),{status:r.status});
  } catch { return NextResponse.json({error:"Could not reach FlashCache API."},{status:502}); }
}