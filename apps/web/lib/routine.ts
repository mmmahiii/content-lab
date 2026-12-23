import type { ReelStatus } from '@/lib/factory';
import type { CreationKind } from '@/lib/studio';

/** Routine posts and storylines: what a page has planned for itself. */

export type RoutineMode = 'off' | 'plan' | 'make';

export interface PlannedPost {
  id: string;
  topic: string;
  first_picture: string;
  why: string;
  this_time: string;
  storyline_id: string | null;
  storyline: string | null;
  kind: CreationKind;
  template_id: string | null;
  template: string;
  only_on: string | null;
  made_by: 'page' | 'you';
  yours: boolean;
  day: string | null;
  reel_id: string | null;
}

export interface MadePost extends PlannedPost {
  reel_status: ReelStatus;
  for_date: string;
  has_video: boolean;
  error: string | null;
  hook: string | null;
  can_retry: boolean;
}

export type StorylineStatus = 'active' | 'resting' | 'ended';

export interface Storyline {
  id: string;
  name: string;
  premise: string;
  who: string;
  direction: string;
  status: StorylineStatus;
  made_by: 'page' | 'you';
  yours: boolean;
  planned: number;
  so_far: { reel_id: string; status: ReelStatus; counts: boolean; what: string }[];
}

export interface RoutineView {
  page: { id: string; handle: string; status: string };
  settings: { mode: RoutineMode; per_day: number; kinds: CreationKind[] };
  kinds_allowed: CreationKind[];
  templates: { id: string; name: string }[];
  today: string;
  posts: PlannedPost[];
  missed: PlannedPost[];
  open_slots: number;
  made: MadePost[];
  storylines: Storyline[];
  note: string;
  planning: boolean;
  paused: boolean;
  can_think: boolean;
  cost: { plan_gbp: number; day_typical_gbp: number; day_most_gbp: number };
}

/** Today, Tomorrow, then "Fri 26 December". */
export function dayLabel(day: string, today: string): string {
  const at = (iso: string) => new Date(`${iso}T12:00:00Z`).getTime();
  const away = Math.round((at(day) - at(today)) / 86_400_000);
  const name = new Date(at(day)).toLocaleDateString('en-GB', {
    weekday: 'short',
    day: 'numeric',
    month: 'long',
    timeZone: 'UTC',
  });
  if (away === 0) return `Today · ${name}`;
  if (away === 1) return `Tomorrow · ${name}`;
  return name;
}
