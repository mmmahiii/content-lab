'use client';

import { ArrowUpRight } from 'lucide-react';
import Link from 'next/link';
import { useState } from 'react';

import { Card, PageHeader, Pill } from '@/components/lab/ui';
import { cn } from '@/lib/cn';

type Status = 'works' | 'experimental' | 'partly' | 'not built' | 'parked';

interface Part {
  name: string;
  status: Status;
  what: string;
  where?: string;
}

interface Section {
  title: string;
  stage?: string;
  parts: Part[];
}

/** Every part of "Content Lab — full plan", where it lives in the app, and how far along it is. */
const PLAN: Section[] = [
  {
    title: 'The factory: making reels',
    stage: 'Plan stages 1-2',
    parts: [
      { name: 'Asset bank with permanent ids, tags, versions, rights and history', status: 'works', what: 'Every picture, sound and hook is a reusable part with a paper trail.', where: '/assets' },
      { name: 'Reuse, transform or create decision', status: 'works', what: 'Before paying for anything the bank is checked; reuse wins.', where: '/assets' },
      { name: 'Reel templates (define once, make in bulk)', status: 'works', what: 'Templates hold the story shape, beats, text look, sound and captions. Plain-English drafting too.', where: '/templates' },
      { name: 'Three creation kinds: text formats, animation, real-life video', status: 'experimental', what: 'Shown apart in the builder. Text works; animation is cartoon pictures with camera moves; real-life moving footage is new.', where: '/create' },
      { name: 'Mass batches on one topic with recurring themes', status: 'experimental', what: 'Pick a topic, things to repeat in every video and how many (up to 100). Spread over formats and angles.', where: '/create' },
      { name: 'Choose for me: the system picks what a reel is about', status: 'experimental', what: 'Suggests a specific topic from the page, what it has learned and its recent reels. You see it first and can change it.', where: '/create' },
      { name: 'Real moving video (clips, AI video within the limit, moving stills)', status: 'experimental', what: 'Being added by the reel engine. Each reel says what it was made from.', where: '/reels' },
      { name: 'Ready-to-post package (video, cover, captions, hashtags, pinned comment, alt text, recipe)', status: 'works', what: 'Download from any approved reel.', where: '/reels' },
      { name: 'Rule-based quality checks (no paid AI on every reel)', status: 'works', what: 'Format, length, sound, cover, repeats, filler phrases.', where: '/reels' },
      { name: 'Per-reel hard limit (10p) and monthly cap (£100), pause everything', status: 'works', what: 'Calls that would pass a limit are refused.', where: '/control' },
      { name: 'Money left per account and spend graph', status: 'works', what: 'Balances you type in, minus tracked spend.', where: '/control' },
      { name: 'Reel families and A/B variants (hook A/B/C, captions, pacing)', status: 'not built', what: 'One concept, several variants tested against each other.' },
      { name: 'Asset packs and the reverse idea generator (pack → ideas → videos)', status: 'not built', what: 'Batch-create 50-200 tagged assets for a niche, then let the system invent reels from them. Plan stage 6.' },
      { name: 'Combinator (1 hook + 2-3 clips + 1 sound + 1 format)', status: 'not built', what: 'One pack yields 100+ reels. Plan stage 6.' },
    ],
  },
  {
    title: 'NPCs: the cast and the people you talk to',
    stage: 'Plan stage 9, pulled forward as the interface',
    parts: [
      { name: 'Each page owned by an NPC with a look on screen', status: 'experimental', what: 'Basil (cooking), Nova (animation), Pip (Marvel + DC text pages).', where: '/' },
      { name: 'Chat with NPCs about their videos', status: 'experimental', what: 'Built-in replies without a key; Claude Haiku (well under 1p a reply) with one.', where: '/' },
      { name: 'NPC asks the most useful questions first', status: 'experimental', what: 'Ranked by how much each answer would help (reviews, results, kill reasons, goal, themes).', where: '/' },
      { name: 'Easy, open-ended NPC setup interview', status: 'experimental', what: 'Look, page, then as many questions as you like; it decides the rest.', where: '/npcs/new' },
      { name: 'Learn button', status: 'experimental', what: 'Studies approvals, kills, results and the Eyes; changes which formats it makes more of.', where: '/' },
      { name: 'Recurring fictional characters per page (cast)', status: 'works', what: 'Profiles and look references per page.', where: '/pages' },
      { name: 'Static backgrounds with a cast talking on the spot', status: 'not built', what: 'Detailed reusable sets with characters placed on top.' },
      { name: 'NPCs collaborating across pages (collabs, guests, rivals)', status: 'not built', what: 'Planned. NPCs do not talk to each other yet.' },
      { name: 'Competing script agents (write, critique, evolve)', status: 'not built', what: 'Cheap way to drop weak scripts before rendering.' },
    ],
  },
  {
    title: 'Pages and the pilot',
    stage: 'Plan stage 3',
    parts: [
      { name: 'Page DNA (niche, audience, voice, style, sound, banned topics)', status: 'works', what: 'Drafted from screenshots or written by hand, you approve it.', where: '/pages' },
      { name: 'Pilot queue: N reels a day, approve or kill, manual posting', status: 'works', what: 'Today tab on each page.', where: '/pages' },
      { name: 'Results typed in 48h after posting', status: 'works', what: 'Views, retention, shares, follows per reel.', where: '/pages' },
      { name: 'Faceless cooking test page', status: 'works', what: '@faceless.kitchen, never posted, for getting quality right.', where: '/pages' },
      { name: 'Routine posts that plan themselves', status: 'experimental', what: 'Plans its next week, with storylines it comes back to. Off until you switch it on, and you can change anything in it.', where: '/routine' },
      { name: 'Automatic results collection', status: 'not built', what: 'Needs Instagram API setup.' },
    ],
  },
  {
    title: 'Senses: Eyes and Ears',
    stage: 'Plan stages 4 and 7 (slim versions pulled forward)',
    parts: [
      { name: 'Eyes: read screenshots of winning reels', status: 'works', what: 'Hook shapes and format picks feed the planner (never copied words).', where: '/eyes' },
      { name: 'Eyes: official Instagram watchlist of niche pages', status: 'works', what: 'Add professional pages in Settings to learn from their standout reels daily. Needs a Meta app and token.', where: '/settings' },
      { name: 'First-frame analyser (does the still stop the scroll?)', status: 'not built', what: 'Plan stage 4.' },
      { name: 'Hook-to-asset matching (first frame objects vs your bank)', status: 'not built', what: '"black frying pan, 91% match, reuse with transform".' },
      { name: 'Ears: sound decided by what is on screen', status: 'works', what: 'Sizzles, pings, typing, room tone; music only from your tracks.', where: '/ears' },
      { name: 'Rhythm mapping (a song’s timing without its audio)', status: 'not built', what: 'Put chops and clicks on a borrowed beat.' },
    ],
  },
  {
    title: 'Hooks and creative intelligence',
    stage: 'Plan stage 4',
    parts: [
      { name: 'Hook written first, ending answers the hook', status: 'works', what: 'Planner rules + caption voice checks.', where: '/templates' },
      { name: 'Generate 10-50 hooks by different mechanisms, test a spread', status: 'not built', what: 'Hook memory updated by early retention.' },
      { name: 'Animation styles as reusable templates (2D, anime, claymation…)', status: 'partly', what: 'One illustrated style exists (Nova’s page). Style and format are not yet separate choices.', where: '/create' },
      { name: 'Cinematic scene planner (light, depth, camera, realism score)', status: 'not built', what: 'Plan stage 10.' },
      { name: 'Object-level scenes and 3D master assets', status: 'not built', what: 'Swap one object and re-render. Plan stage 10.' },
    ],
  },
  {
    title: 'Learning loop',
    stage: 'Plan stage 5',
    parts: [
      { name: 'Per-format scores from approvals, kills and views', status: 'experimental', what: 'NPC Learn button; better formats get a bigger share of each batch.', where: '/' },
      { name: 'Idea score (novelty × pattern × emotion × platform × fit)', status: 'not built', what: 'Terms still need real definitions.' },
      { name: 'Hook drops: learn from ~100 hooks at a time', status: 'works', what: 'Paste a pile of hooks; sorted by shape for free, NPCs learn at once and show what changes in their next 20 videos.', where: '/learn' },
      { name: 'Exploit (70% proven) and explore (30% new)', status: 'works', what: 'Used for hook shapes, formats and the Eyes template pick.', where: '/learn' },
      { name: 'Mutation mode', status: 'not built', what: 'Small changes to a winning video (new hook, new ending) to find a better version.', where: '/learn' },
      { name: 'Chaos mode', status: 'not built', what: 'A small slice of deliberately weird videos to find the next big shape.', where: '/learn' },
      { name: 'Format fatigue', status: 'not built', what: 'Notice when a winning format starts to tire and rest it.' },
      { name: 'Reel snapshots (several frames per reel)', status: 'not built', what: 'Today: one screenshot or a pasted hook per reel.' },
      { name: 'Per-part performance (each hook, background, sound scored)', status: 'not built', what: 'Data is recorded; scoring is not.' },
    ],
  },
  {
    title: 'Network, posting and lanes',
    stage: 'Plan stages 7-8 and 11',
    parts: [
      { name: 'Trend layer and timing engine (TCVE)', status: 'not built', what: 'Is now the right moment for this reel?' },
      { name: 'Automated posting and the portfolio scheduler', status: 'not built', what: 'Posting is manual for now.' },
      { name: 'Lane B: the side clipper (clips from long-form)', status: 'not built', what: 'Rights-aware clip allocator across pages.' },
      { name: 'Markets and languages (localisation)', status: 'not built', what: 'Same idea adapted per country, language and platform.' },
      { name: 'Information / entertainment halves, with a facts check', status: 'not built', what: 'Information pages need sources for every claim (Pip’s pages carry this warning).' },
    ],
  },
  {
    title: 'The product and money',
    stage: 'Plan stage 12',
    parts: [
      { name: 'Quick Reel: hook-first interactive maker (seed of the product)', status: 'works', what: 'Its own tab, unchanged.', where: '/make' },
      { name: 'Interactive reel creation app for other people', status: 'not built', what: 'A separate startup, once the network earns.' },
      { name: 'Monetisation (affiliates, own products, sponsors, disclosed)', status: 'not built', what: '' },
    ],
  },
  {
    title: 'Parked ideas (from ChatGPT, not commitments)',
    parts: [
      { name: 'Narrative State Engine (pages as evolving worlds)', status: 'partly', what: 'Started on the Routine page: ongoing storylines, returning characters and nods to older reels. Rivals and guests from other pages come with the NPC network.', where: '/routine' },
      { name: 'Synthetic audience testing', status: 'parked', what: 'Only once real data can calibrate it.' },
      { name: 'Reality Distillation (tiny realism patterns)', status: 'parked', what: 'Timings would have to be learned from real reels.' },
    ],
  },
];

const BADGE: Record<Status, { label: string; tone: string }> = {
  works: { label: 'Works', tone: 'approved' },
  experimental: { label: 'Experimental', tone: 'draft' },
  partly: { label: 'Partly built', tone: 'draft' },
  'not built': { label: 'Not built yet', tone: 'neutral' },
  parked: { label: 'Parked', tone: 'retired' },
};

export function PlanMap() {
  const [filter, setFilter] = useState<Status | 'all'>('all');
  const all = PLAN.flatMap((s) => s.parts);
  const counts = Object.fromEntries(
    (Object.keys(BADGE) as Status[]).map((k) => [k, all.filter((p) => p.status === k).length]),
  );
  return (
    <>
      <PageHeader
        title="The plan"
        subtitle="Every part of the full plan, where it lives in the app, and how far along it is. Nothing is hidden: parts that aren't built yet are listed too."
      />
      <div className="mb-5 flex flex-wrap gap-2">
        {(['all', ...Object.keys(BADGE)] as (Status | 'all')[]).map((k) => (
          <button
            key={k}
            type="button"
            onClick={() => setFilter(k)}
            className={cn('rounded-full border px-3 py-1.5 text-xs font-semibold', filter === k ? 'border-fg bg-fg text-ink' : 'border-line text-fg-muted hover:text-fg')}
          >
            {k === 'all' ? `All (${all.length})` : `${BADGE[k].label} (${counts[k]})`}
          </button>
        ))}
      </div>
      <div className="space-y-5">
        {PLAN.map((section) => {
          const parts = section.parts.filter((p) => filter === 'all' || p.status === filter);
          if (!parts.length) return null;
          return (
            <Card key={section.title}>
              <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
                <h2 className="font-bold">{section.title}</h2>
                {section.stage ? <span className="text-xs text-fg-subtle">{section.stage}</span> : null}
              </div>
              <div className="divide-y divide-line">
                {parts.map((p) => {
                  const row = (
                    <div className={cn('flex items-start gap-3 py-2.5', p.status === 'not built' || p.status === 'parked' ? 'opacity-60' : '')}>
                      <div className="min-w-0 flex-1">
                        <div className="text-sm font-semibold">{p.name}</div>
                        {p.what ? <div className="text-xs text-fg-muted">{p.what}</div> : null}
                      </div>
                      <Pill tone={BADGE[p.status].tone}>{BADGE[p.status].label}</Pill>
                      {p.where ? <ArrowUpRight className="h-4 w-4 shrink-0 text-fg-subtle" /> : <span className="w-4" />}
                    </div>
                  );
                  return p.where ? (
                    <Link key={p.name} href={p.where} className="block rounded-lg hover:bg-white/4">
                      {row}
                    </Link>
                  ) : (
                    <div key={p.name}>{row}</div>
                  );
                })}
              </div>
            </Card>
          );
        })}
      </div>
    </>
  );
}
