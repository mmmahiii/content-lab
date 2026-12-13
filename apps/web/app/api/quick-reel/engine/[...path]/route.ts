import { NextResponse } from 'next/server';

export const runtime = 'nodejs';
export const dynamic = 'force-dynamic';

/**
 * Forwards Quick Reel calls to the local Quick Reel service (packages/quick-reel, FastAPI).
 * Only the paths the app uses are allowed through.
 */
// The factory service serves Quick Reel under /quick-reel (one service for everything).
const DEFAULT_ENGINE_URL = 'http://127.0.0.1:8000/quick-reel';
const POST_PATHS = new Set(['hooks', 'branches', 'compose', 'soundtrack', 'exports']);
const FILE_PATH = /^(soundtracks|exports)\/[0-9a-f]{8,64}\/file$/;

function engineUrl(): string {
  return (process.env.QUICK_REEL_ENGINE_URL ?? DEFAULT_ENGINE_URL).replace(/\/$/, '');
}

const unreachable = () =>
  NextResponse.json(
    { detail: 'The Content Lab service is not running. Start it on port 8000, then try again.' },
    { status: 503 },
  );

type Params = { params: Promise<{ path: string[] }> };

export async function POST(request: Request, { params }: Params) {
  const path = (await params).path.join('/');
  if (!POST_PATHS.has(path)) return NextResponse.json({ detail: 'Not found' }, { status: 404 });
  let response: Response;
  try {
    response = await fetch(`${engineUrl()}/${path}`, {
      method: 'POST',
      headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
      body: (await request.text()) || '{}',
      cache: 'no-store',
    });
  } catch {
    return unreachable();
  }
  return new NextResponse(await response.text(), {
    status: response.status,
    headers: { 'Content-Type': response.headers.get('content-type') ?? 'application/json' },
  });
}

export async function GET(request: Request, { params }: Params) {
  const path = (await params).path.join('/');
  if (!FILE_PATH.test(path)) return NextResponse.json({ detail: 'Not found' }, { status: 404 });
  const range = request.headers.get('range');
  let response: Response;
  try {
    response = await fetch(`${engineUrl()}/${path}`, {
      headers: range ? { Range: range } : {},
      cache: 'no-store',
    });
  } catch {
    return unreachable();
  }
  if (!response.ok && response.status !== 206) {
    return new NextResponse(await response.text(), {
      status: response.status,
      headers: { 'Content-Type': response.headers.get('content-type') ?? 'application/json' },
    });
  }
  const headers = new Headers();
  for (const name of ['content-type', 'content-length', 'content-range', 'accept-ranges', 'etag']) {
    const value = response.headers.get(name);
    if (value) headers.set(name, value);
  }
  // Files are content-addressed: the same id always means the same bytes.
  headers.set('Cache-Control', 'private, max-age=31536000, immutable');
  if (new URL(request.url).searchParams.get('download') === '1') {
    const id = path.split('/')[1].slice(0, 12);
    const ext = path.startsWith('exports') ? 'mp4' : 'wav';
    headers.set('Content-Disposition', `attachment; filename="quick-reel-${id}.${ext}"`);
  }
  return new NextResponse(response.body, { status: response.status, headers });
}
