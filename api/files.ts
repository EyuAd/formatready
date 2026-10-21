import { createHmac, timingSafeEqual } from 'node:crypto';
import { issueSignedToken, presignUrl } from '@vercel/blob';

const DOCX = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document';
const HEADERS = {'Cache-Control': 'private, no-store', 'Referrer-Policy': 'no-referrer'};

type Capability = { path: string; exp: number } & (
  { op: 'put'; size: number } | { op: 'get'; size?: number }
);

export function verifyCapability(capability: unknown, secret: string | undefined, now = Date.now()): Capability {
  if (!secret || typeof capability !== 'string' || capability.length > 1500) throw new Error('Invalid grant');
  const [encoded, signature, extra] = capability.split('.');
  if (!encoded || !signature || extra || !/^[a-f0-9]{64}$/.test(signature)) throw new Error('Invalid signature');
  const expected = createHmac('sha256', secret).update(encoded).digest();
  if (!timingSafeEqual(Buffer.from(signature, 'hex'), expected)) throw new Error('Invalid signature');
  const value: unknown = JSON.parse(Buffer.from(encoded, 'base64url').toString('utf8'));
  if (typeof value !== 'object' || value === null || Array.isArray(value)) throw new Error('Invalid grant');
  const grant = value as Record<string, unknown>;
  if (typeof grant.exp !== 'number' || !Number.isInteger(grant.exp) || grant.exp * 1000 <= now || grant.exp * 1000 > now + 301000) throw new Error('Expired grant');
  if ((grant.op !== 'put' && grant.op !== 'get') || typeof grant.path !== 'string' ||
      !/^(pending\/[a-f0-9-]{36}\/original\.docx|[a-f0-9-]{36}\/(original\.docx|work-[a-f0-9-]{36}\/(formatted\.(docx|pdf)|page-[0-9]+\.png))|guidelines\/[a-f0-9]{32}\.bin)$/.test(grant.path)) throw new Error('Invalid path');
  if (grant.op === 'put' && (!grant.path.startsWith('pending/') || typeof grant.size !== 'number' || !Number.isInteger(grant.size) || grant.size < 100 || grant.size > 20 * 1024 * 1024)) throw new Error('Invalid upload');
  return grant as Capability;
}

async function handle(request: Request): Promise<Response> {
  let grant: Capability;
  try {
    const body: unknown = request.method === 'POST' ? await request.json() : null;
    const cap = request.method === 'POST' ? (typeof body === 'object' && body !== null && 'capability' in body ? body.capability : undefined) : new URL(request.url).searchParams.get('cap');
    grant = verifyCapability(cap, process.env.BLOB_BRIDGE_SECRET);
    if (request.method === 'GET' && grant.op !== 'get') throw new Error('Wrong method');
  } catch {
    return Response.json({error: 'This file link has expired. Please try again.'}, {status: 403, headers: HEADERS});
  }
  try {
    const validUntil = grant.exp * 1000;
    const limits = grant.op === 'put' ? {maximumSizeInBytes: grant.size, allowedContentTypes: [DOCX]} : {};
    const signed = await issueSignedToken({pathname: grant.path, operations: [grant.op], validUntil, ...limits});
    const options = grant.op === 'put' ? {...limits, addRandomSuffix: false, allowOverwrite: false} : {useCache: false};
    const {presignedUrl} = await presignUrl(signed, {operation: grant.op, pathname: grant.path, access: 'private', validUntil, ...options});
    if (request.method === 'GET') return new Response(null, {status: 302, headers: {...HEADERS, Location: presignedUrl}});
    return Response.json({url: presignedUrl}, {headers: HEADERS});
  } catch (error) {
    console.error('Private file grant failed', error instanceof Error ? error.name : 'UnknownError');
    return Response.json({error: 'File storage is temporarily unavailable. Please retry.'}, {status: 503, headers: HEADERS});
  }
}

export const GET = handle;
export const POST = handle;
