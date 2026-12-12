import { proxyJsonGet } from '../../../../../../_lib/api-proxy';

/** A page's reels (optional `status`, `origin`, `family_id` filters pass through). */
export async function GET(
  request: Request,
  { params }: { params: Promise<{ orgId: string; pageId: string }> },
) {
  const { orgId, pageId } = await params;
  return proxyJsonGet(request, `/orgs/${orgId}/pages/${pageId}/reels`);
}
