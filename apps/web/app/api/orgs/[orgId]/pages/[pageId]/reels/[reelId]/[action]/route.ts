import { NextResponse } from 'next/server';

import { proxyJsonPost } from '../../../../../../../../_lib/api-proxy';

/** Review transitions the Studio offers. Anything else is refused here, not at the API. */
const ACTIONS = new Set(['approve', 'archive', 'mark-posted']);

export async function POST(
  request: Request,
  {
    params,
  }: { params: Promise<{ orgId: string; pageId: string; reelId: string; action: string }> },
) {
  const { orgId, pageId, reelId, action } = await params;
  if (!ACTIONS.has(action)) {
    return NextResponse.json({ detail: `Unknown reel action: ${action}` }, { status: 404 });
  }
  return proxyJsonPost(request, `/orgs/${orgId}/pages/${pageId}/reels/${reelId}/${action}`);
}
