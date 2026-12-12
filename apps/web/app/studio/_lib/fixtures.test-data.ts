import type { Org, Page, StudioReel } from './types';

export const ORG: Org = {
  id: '11111111-1111-4111-8111-111111111111',
  name: 'Demo Org',
  slug: 'demo',
};

export const PAGES: Page[] = [
  {
    id: '22222222-2222-4222-8222-222222222222',
    org_id: ORG.id,
    platform: 'instagram',
    display_name: 'Crispy Kitchen',
    handle: 'crispykitchen',
    metadata: {
      niche: 'cooking',
      persona: { audience: 'busy home cooks', content_pillars: ['air fryer', '5-minute meals'] },
    },
  },
  {
    id: '33333333-3333-4333-8333-333333333333',
    org_id: ORG.id,
    platform: 'tiktok',
    display_name: 'Desk Fit',
    handle: null,
    metadata: { niche: 'fitness' },
  },
];

let n = 0;
export function reel(
  overrides: Partial<StudioReel> = {},
  quick: Record<string, unknown> | null = {},
): StudioReel {
  n += 1;
  const id = `44444444-4444-4444-8444-${String(n).padStart(12, '0')}`;
  return {
    id,
    org_id: ORG.id,
    page_id: PAGES[0]!.id,
    reel_family_id: '55555555-5555-4555-8555-555555555555',
    origin: 'generated',
    status: 'ready',
    variant_label: 'listicle / punchy / question',
    external_reel_id: null,
    metadata:
      quick === null
        ? { source: 'pipeline' }
        : {
            source: 'quick_reel',
            quick_reel: {
              topic: 'air fryer salmon',
              hook: {
                overlay_text: 'Stop overcooking salmon',
                spoken_line: 'You are overcooking it.',
              },
              caption: 'Crispy outside, soft inside.\n#salmon',
              render: { render_id: 'abcdef0123456789', duration_seconds: 15 },
              qa: { status: 'pass', blocking_gates: [], warnings: [] },
              ...quick,
            },
          },
    approved_at: null,
    approved_by: null,
    posted_at: null,
    posted_by: null,
    created_at: '2026-12-10T10:00:00Z',
    updated_at: '2026-12-10T10:00:00Z',
    ...overrides,
  };
}
