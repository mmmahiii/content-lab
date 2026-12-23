import { NextResponse } from 'next/server';

export const runtime = 'nodejs';
export const dynamic = 'force-dynamic';

/**
 * Forwards calls to the local Content Lab factory service (packages/factory, FastAPI).
 * JSON, multipart uploads and file downloads (with Range) pass straight through.
 */
const DEFAULT_FACTORY_URL = 'http://127.0.0.1:8000';
const SAFE_SEGMENT = /^[A-Za-z0-9_.-]+$/;
const PASS_HEADERS = [
  'content-type',
  'content-length',
  'content-range',
  'accept-ranges',
  'etag',
  'cache-control',
  'content-disposition',
  'x-text-check',
  'last-modified',
];

function factoryUrl(): string {
  return (process.env.CONTENT_LAB_FACTORY_URL ?? DEFAULT_FACTORY_URL).replace(/\/$/, '');
}

type Params = { params: Promise<{ path: string[] }> };

async function forward(request: Request, { params }: Params): Promise<Response> {
  const segments = (await params).path;
  if (!segments.length || segments.some((s) => !SAFE_SEGMENT.test(s) || s === '..')) {
    return NextResponse.json({ detail: 'Not found' }, { status: 404 });
  }
  const url = new URL(request.url);
  const target = `${factoryUrl()}/${segments.join('/')}${url.search}`;
  const headers = new Headers();
  for (const name of ['content-type', 'range', 'accept']) {
    const value = request.headers.get(name);
    if (value) headers.set(name, value);
  }
  const hasBody = !['GET', 'HEAD'].includes(request.method);
  let response: Response;
  try {
    response = await fetch(target, {
      method: request.method,
      headers,
      body: hasBody ? await request.arrayBuffer() : undefined,
      cache: 'no-store',
    });
  } catch {
    return NextResponse.json(
      {
        detail:
          'The Content Lab service is not running. Start it (see the README), then try again.',
      },
      { status: 503 },
    );
  }
  const out = new Headers();
  for (const name of PASS_HEADERS) {
    const value = response.headers.get(name);
    if (value) out.set(name, value);
  }
  return new NextResponse(response.body, { status: response.status, headers: out });
}

export const GET = forward;
export const POST = forward;
export const PUT = forward;
export const PATCH = forward;
export const DELETE = forward;
