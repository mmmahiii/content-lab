/** API shapes the Studio reads (snake_case, as FastAPI returns them). */
export type { Org, Page } from '../../make/_lib/types';

/** `apps/api/src/content_lab_api/schemas/reels.py::ReelOut`. */
export interface StudioReel {
  id: string;
  org_id: string;
  page_id: string;
  reel_family_id: string;
  origin: 'generated' | 'observed';
  status: string;
  variant_label: string | null;
  external_reel_id: string | null;
  metadata: Record<string, unknown>;
  approved_at: string | null;
  approved_by: string | null;
  posted_at: string | null;
  posted_by: string | null;
  created_at: string;
  updated_at: string;
}

export type ReelAction = 'approve' | 'archive' | 'mark-posted';
