import { NextRequest, NextResponse } from "next/server";
export const runtime = "nodejs";
export async function POST(req: NextRequest) {
  const base=process.env.FLASHCACHE_API_URL, tenant=process.env.FLASHCACHE_TENANT_ID||"demo", namespace=process.env.FLASHCACHE_NAMESPACE||"production";
  const b=await req.json().catch(()=>null) as null|{action:string;key:string;value?:unknown;ttl?:number};
  if(!base||!b||!b.key||!["get","put","delete"].includes(b.action)) return NextResponse.json({error:"Invalid request or missing API configuration."},{status:400});
  const write=b.action==="put"||b.action==="delete", token=write?process.env.FLASHCACHE_WRITE_TOKEN:process.env.FLASHCACHE_READ_TOKEN;
  if(!token) return NextResponse.json({error:"Missing server token configuration."},{status:503});
  try {
    const r=await fetch(`${base.replace(/\/$/,"")}/v1/cache/${encodeURIComponent(b.key)}`,{
      method:b.action==="put"?"PUT":b.action==="delete"?"DELETE":"GET",
      headers:{Authorization:`Bearer ${token}`,"X-Tenant-ID":tenant,"X-Namespace":namespace,...(b.action==="put"?{"Content-Type":"application/json"}:{})},
      ...(b.action==="put"?{body:JSON.stringify({value:b.value,ttl:b.ttl||300})}:{}),cache:"no-store"
    });
    return NextResponse.json(await r.json().catch(()=>({status:r.status})),{status:r.status});
  } catch { return NextResponse.json({error:"Could not reach FlashCache API."},{status:502}); }
}