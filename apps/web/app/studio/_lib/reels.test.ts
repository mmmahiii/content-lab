import { describe, expect, it } from 'vitest';

import { reel } from './fixtures.test-data';
import { actionsFor, countLanes, laneOf, newestFirst, timeAgo, viewOf } from './reels';

describe('laneOf', () => {
  it('splits ready reels on the approval stamp and maps the other statuses', () => {
    expect(laneOf({ status: 'ready', approved_at: null })).toBe('review');
    expect(laneOf({ status: 'ready', approved_at: '2026-12-11T00:00:00Z' })).toBe('approved');
    expect(laneOf({ status: 'posted', approved_at: null })).toBe('posted');
    expect(laneOf({ status: 'qa_failed', approved_at: null })).toBe('failed');
    expect(laneOf({ status: 'archived', approved_at: null })).toBe('archived');
    expect(laneOf({ status: 'generating', approved_at: null })).toBe('working');
  });

  it('only offers transitions the API accepts', () => {
    expect(actionsFor('review')).toEqual(['approve', 'archive']);
    expect(actionsFor('approved')).toEqual(['mark-posted', 'archive']);
    expect(actionsFor('posted')).toEqual([]);
    expect(actionsFor('failed')).toEqual([]);
  });

  it('counts every lane', () => {
    const counts = countLanes([
      reel(),
      reel(),
      reel({ approved_at: '2026-12-11T00:00:00Z' }),
      reel({ status: 'posted' }),
    ]);
    expect(counts).toEqual({
      review: 2,
      approved: 1,
      posted: 1,
      failed: 0,
      archived: 0,
      working: 0,
    });
  });
});

describe('viewOf', () => {
  it('reads the Quick Reel metadata a reviewer needs', () => {
    const view = viewOf(reel());
    expect(view.title).toBe('Stop overcooking salmon');
    expect(view.topic).toBe('air fryer salmon');
    expect(view.caption).toContain('#salmon');
    expect(view.source).toBe('Quick Reel');
    expect(view.videoPath).toMatch(
      /^\/api\/orgs\/[0-9a-f-]+\/quick-reel\/renders\/abcdef0123456789\/file$/,
    );
    expect(view.qa.status).toBe('pass');
  });

  it('copes with reels that were never exported or come from the pipeline', () => {
    const noRender = viewOf(
      reel({}, { render: null, qa: { status: 'not_run', reason: 'No render was exported.' } }),
    );
    expect(noRender.videoPath).toBeNull();
    expect(noRender.qa).toMatchObject({ status: 'not_run', note: 'No render was exported.' });

    const pipeline = viewOf(reel({ variant_label: 'Variant B' }, null));
    expect(pipeline.title).toBe('Variant B');
    expect(pipeline.source).toBe('pipeline');
    expect(pipeline.qa.status).toBe('unknown');
  });

  it('refuses a render id that is not a hex id', () => {
    expect(viewOf(reel({}, { render: { render_id: '../../etc' } })).videoPath).toBeNull();
  });

  it('lists blocking gates and warnings by name', () => {
    const view = viewOf(
      reel(
        {},
        {
          qa: {
            status: 'fail',
            blocking_gates: ['black_frames'],
            warnings: [{ gate_name: 'loudness' }],
          },
        },
      ),
    );
    expect(view.qa.blocking).toEqual(['black_frames']);
    expect(view.qa.warnings).toEqual(['loudness']);
  });
});

describe('ordering and time', () => {
  it('sorts newest first', () => {
    const older = reel({ created_at: '2026-12-01T00:00:00Z' });
    const newer = reel({ created_at: '2026-12-09T00:00:00Z' });
    expect(newestFirst([older, newer]).map((r) => r.id)).toEqual([newer.id, older.id]);
  });

  it('says how long ago in short words', () => {
    const now = Date.parse('2026-12-12T12:00:00Z');
    expect(timeAgo('2026-12-12T11:59:40Z', now)).toBe('just now');
    expect(timeAgo('2026-12-12T11:55:00Z', now)).toBe('5m ago');
    expect(timeAgo('2026-12-12T09:00:00Z', now)).toBe('3h ago');
    expect(timeAgo('2026-12-10T12:00:00Z', now)).toBe('2d ago');
    expect(timeAgo('not a date', now)).toBe('');
  });
});
