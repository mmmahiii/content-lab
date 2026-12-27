'use client';

import { ArrowUpRight } from 'lucide-react';
import Link from 'next/link';
import { useState } from 'react';

import { Card, PageHeader, Pill } from '@/components/lab/ui';
import { cn } from '@/lib/cn';

type Status = 'works' | 'unchecked' | 'working on' | 'partly' | 'not built' | 'later' | 'parked';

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
      { name: 'Drawn animation with moving characters', status: 'works', what: 'Seen in reels 40, 41, 42, 44 and 45: drawn, moving and narrated. No templates and no fixed story shape.', where: '/create' },
      { name: 'How good the animation looks', status: 'unchecked', what: 'Characters, animals, objects, places and camera were rebuilt. Reels 46 to 48 were wrongly stopped before drawing; that is fixed, but no animation has been made since.', where: '/create' },
      { name: 'Animation quality choice', status: 'unchecked', what: 'Standard is the default. Better, Much better and 3D look cost nothing extra but take a minute or two longer. The content stays the same.', where: '/create' },
      { name: 'AI-filmed 3D', status: 'partly', what: 'About £1.17 a reel. Only one 4-second scene has been filmed, and it had mistakes. Not ready for a full reel.', where: '/create' },
      { name: 'Real 3D at four levels, built by this computer', status: 'unchecked', what: 'Modelled people, animals and places, drawn with the free program Blender. From Rough (a first try in Blender, the fastest) through Simple and Good to Best (by far the slowest). None costs extra. No real reel has been made with it yet.', where: '/create' },
      { name: 'Better model planning every reel’s scenes', status: 'not built', what: 'Weak spot: after the idea and script, the 10p limit usually leaves only enough for the cheaper model, which left things out of reel 45.' },
      { name: 'Finished pictures checked against the script', status: 'not built', what: 'Weak spot: nothing checks that every scene shows all the script says.' },
      { name: 'Actions it can’t draw yet', status: 'not built', what: 'For example breathing fire, worn capes and blankets, and animals riding things.' },
      { name: 'A range of 3D quality', status: 'not built', what: 'Several 3D levels, like the drawn ones.' },
      { name: 'Automatic quality choice in mass batches', status: 'not built', what: 'The system decides which reel gets which quality, balancing price and message. Needs real view numbers to do well.' },
      { name: 'Speed', status: 'works', what: 'Recent Standard reels took about 6 minutes, down from up to 23. Six still frames are checked before the full draw.', where: '/reels' },
      { name: 'Text reel templates', status: 'unchecked', what: '21 moving looks and one live builder. Reel 49 was hard to follow, so designs now suit the topic, say the point plainly and leave more reading time. No real reel has tested this yet.', where: '/templates' },
      { name: 'Still-picture templates', status: 'unchecked', what: 'Their own template type, never used for a real reel. The 10p limit allows one or two new pictures, so scenes share them.', where: '/templates' },
      { name: 'Asset bank with permanent ids, tags, versions, rights and history', status: 'works', what: 'Every picture, sound and hook is a reusable part with a paper trail.', where: '/assets' },
      { name: 'Reuse, transform or create decision', status: 'unchecked', what: 'Sounds are reused well. An old picture is now reused only if it shows what the scene describes.', where: '/assets' },
      { name: 'Mass batches on one topic with recurring themes', status: 'unchecked', what: 'Up to 100 reels on one topic. Each script sees the earlier ones, so ideas stay different.', where: '/create' },
      { name: 'Choose for me: the system picks what a reel is about', status: 'unchecked', what: 'Suggests a specific topic from the page, what it has learned and its recent reels. You see it first and can change it.', where: '/create' },
      { name: 'Ready-to-post package (video, cover, captions, hashtags, pinned comment, alt text, recipe)', status: 'unchecked', what: 'Download kits for Instagram, Shorts and TikTok from any approved reel.', where: '/reels' },
      { name: 'Quality checks with one free redo', status: 'unchecked', what: 'Six still frames are checked first, and the designer is told what failed. The finished video is checked too.', where: '/reels' },
      { name: 'Warnings, reel report and type labels', status: 'works', what: 'Each reel shows what really made it, how long it took, what it cost, and why it struggled if it did.', where: '/reels' },
      { name: 'Per-reel hard limit (10p) and monthly cap (£100), pause everything', status: 'unchecked', what: 'Calls that would pass a limit are refused. The last test reel cost 9.75p. AI-filmed 3D has its own £2 limit.', where: '/control' },
      { name: 'Money left per account and spend graph', status: 'unchecked', what: 'What is left on each account, and what went where this month.', where: '/control' },
      { name: 'App updates itself after a merge', status: 'works', what: 'Waits for running reels, then updates within about a minute.' },
      { name: 'Automatic checks for the app’s screens', status: 'not built', what: 'Weak spot: the green tick on GitHub covers making reels, not the screens. Turning the rest on needs your yes.' },
      { name: 'Daily backups and restore', status: 'works', what: 'Backing up and restoring both worked on a copy of the real data.', where: '/settings' },
      { name: 'Realistic live action', status: 'later', what: 'Switched off. For later, once pages are established: only proven winners get remade, on its own budget.' },
      { name: 'Reel families and A/B variants (hook A/B/C, captions, pacing)', status: 'not built', what: 'One concept, several variants tested against each other.' },
      { name: 'Longer animation', status: 'not built', what: 'Reels are short for now. Longer animated stories with real development are the end goal.' },
      { name: 'Asset packs and the reverse idea generator (pack → ideas → videos)', status: 'not built', what: 'Batch-create 50-200 tagged assets for a niche, then let the system invent reels from them. Plan stage 6.' },
      { name: 'Combinator (1 hook + 2-3 clips + 1 sound + 1 format)', status: 'not built', what: 'One pack yields 100+ reels. Plan stage 6.' },
    ],
  },
  {
    title: 'NPCs: the cast and the people you talk to',
    stage: 'Plan stage 9, pulled forward as the interface',
    parts: [
      { name: 'Each page owned by an NPC with a look on screen', status: 'unchecked', what: 'Basil (cooking), Nova (animation), Pip (Marvel + DC). One NPC can make every kind of reel.', where: '/' },
      { name: 'Chat with NPCs about their videos', status: 'unchecked', what: 'Ask about their videos, or tell them what to change.', where: '/' },
      { name: 'NPC asks the most useful questions first', status: 'unchecked', what: 'Ranked by how much each answer would help.', where: '/' },
      { name: 'Easy, open-ended NPC setup interview', status: 'unchecked', what: 'Look, page, then as many questions as you like; it decides the rest.', where: '/npcs/new' },
      { name: 'Learn button', status: 'unchecked', what: 'Studies approvals, kills, results and the Eyes, then changes what it makes more of.', where: '/' },
      { name: 'Recurring fictional characters per page (cast)', status: 'unchecked', what: 'Profiles and look references per page.', where: '/pages' },
      { name: 'Recurring drawn characters, places and props', status: 'unchecked', what: 'A page keeps everyone its drawn reels show and can bring them back looking the same. Optional for each reel.' },
      { name: 'Drawn characters who talk to the viewer', status: 'unchecked', what: 'A person or an animal can say the script straight to the viewer, instead of a realistic AI person.' },
      { name: 'Static backgrounds with a cast talking on the spot', status: 'not built', what: 'Detailed reusable sets with characters placed on top.' },
      { name: 'NPCs collaborating across pages (collabs, guests, rivals)', status: 'not built', what: 'NPCs do not talk to each other yet.' },
      { name: 'Competing script agents (write, critique, evolve)', status: 'not built', what: 'Cheap way to drop weak scripts before drawing them.' },
    ],
  },
  {
    title: 'Pages and the pilot',
    stage: 'Plan stage 3',
    parts: [
      { name: 'Page DNA (niche, audience, voice, style, sound, banned topics)', status: 'unchecked', what: 'Drafted from screenshots or written by hand, you approve it.', where: '/pages' },
      { name: 'Test pages', status: 'works', what: 'Couples, cooking, founders, Marvel and DC, for getting quality right. @lovedripworld is paused until reels are good.', where: '/pages' },
      { name: 'Pilot queue: N reels a day, approve or kill, manual posting', status: 'unchecked', what: 'Today tab on each page.', where: '/pages' },
      { name: 'Results typed in 48h after posting', status: 'unchecked', what: 'Views, retention, shares, follows per reel. None entered yet. On a copy of the app, they did reach the script writer.', where: '/pages' },
      { name: 'Routine posts and storylines', status: 'unchecked', what: 'A page plans its own next 7 days, and can make the reels too if you allow it. Off until you switch it on, never posts. Real planning quality not seen yet.', where: '/routine' },
      { name: 'Automatic results collection', status: 'unchecked', what: 'Reads shares, saves and watch time from your own posted reels. Needs the Instagram setup and posted reels.' },
    ],
  },
  {
    title: 'Senses: Eyes and Ears',
    stage: 'Plan stages 4 and 7 (slim versions pulled forward)',
    parts: [
      { name: 'Eyes: read screenshots of winning reels', status: 'unchecked', what: 'Has read 10 cooking screenshots. Not yet shown to make better reels.', where: '/eyes' },
      { name: 'Automatic learning from short videos, like scrolling', status: 'working on', what: 'One scroll has run: 10 random videos, 4 useful, no lesson yet. Next: each NPC learns from videos like the ones it makes, plus one random video per scroll, for the same 3p a day.', where: '/learn' },
      { name: 'Learning from recordings of your own scrolling', status: 'unchecked', what: 'Record your phone screen while you scroll, drop the video in, and the app studies each reel in it. No real recording tried yet.', where: '/learn' },
      { name: 'Watching chosen Instagram pages', status: 'unchecked', what: 'An optional extra, not the main way it learns. No pages added yet.', where: '/settings' },
      { name: 'Ears: real sounds decided by what is on screen', status: 'works', what: 'Quiet real sounds that follow the scene. No computer-made music, ever.', where: '/ears' },
      { name: 'Music from your own tracks', status: 'not built', what: 'Only tracks you add and have the rights to. None added yet.' },
      { name: 'First-frame analyser (does the still stop the scroll?)', status: 'partly', what: 'First frames are read from screenshots and scored in scripts. Checking any reel you point at isn’t built.' },
      { name: 'Hook-to-asset matching (first frame objects vs your bank)', status: 'not built', what: '"black frying pan, 91% match, reuse with transform".' },
      { name: 'Rhythm mapping (a song’s timing without its audio)', status: 'not built', what: 'Put chops and clicks on a borrowed beat.' },
    ],
  },
  {
    title: 'Hooks and creative intelligence',
    stage: 'Plan stage 4',
    parts: [
      { name: 'Subject clear in the first split second', status: 'unchecked', what: 'The real thing on screen at 0 seconds. A goal in any form, never a fixed structure.' },
      { name: 'Scripts with one clear intention', status: 'unchecked', what: 'Several ideas are compared, a fresh reader checks the point is clear, and flat lines are rewritten. Better scripts are not proven yet.' },
      { name: 'Narration that fits the style', status: 'works', what: 'Every recent animation is narrated at a clear volume, with one voice per page.' },
      { name: 'Captions that show the spoken words', status: 'works', what: 'Timed to the pauses in the voice, which halved the timing error on 8 real reels.' },
      { name: 'Visual styles, chosen automatically', status: 'works', what: 'Each page has a home look and each reel gets its own version. You can pick one instead.', where: '/create' },
      { name: 'Generate 10-50 hooks by different mechanisms, test a spread', status: 'not built', what: 'Hook memory updated by early retention.' },
      { name: 'Cinematic scene planner (light, depth, camera, realism score)', status: 'partly', what: 'An art director plans layers, camera and timing. Realistic light and the realism score aren’t built.' },
      { name: 'Object-level scenes and 3D master assets', status: 'not built', what: 'Swap one object and re-render. Plan stage 10.' },
    ],
  },
  {
    title: 'Learning loop',
    stage: 'Plan stage 5',
    parts: [
      { name: 'Per-format scores from approvals, kills and views', status: 'unchecked', what: 'Better formats get a bigger share of each batch.', where: '/' },
      { name: 'Hook drops: learn from ~100 hooks at a time', status: 'unchecked', what: 'Paste a pile of hooks and see what changes in the next videos.', where: '/learn' },
      { name: 'Learn from your posted reels', status: 'unchecked', what: 'Typed-in results feed the next reels. Needs posted reels first.', where: '/learn' },
      { name: 'Learning at volume, several times a day', status: 'partly', what: 'Automatic learning is built for a few videos at a time. Reaching around 100 at a time is still to come.' },
      { name: 'Exploit (70% proven) and explore (30% new)', status: 'unchecked', what: 'Used for hook shapes, formats and the Eyes pick.', where: '/learn' },
      { name: 'Mutation mode', status: 'not built', what: 'Small changes to a winning video (new hook, new ending) to find a better version.', where: '/learn' },
      { name: 'Chaos mode', status: 'not built', what: 'A small slice of deliberately weird videos to find the next big shape.', where: '/learn' },
      { name: 'Format fatigue', status: 'not built', what: 'Notice when a winning format starts to tire and rest it.' },
      { name: 'Idea score (novelty × pattern × emotion × platform × fit)', status: 'not built', what: 'Terms still need real definitions.' },
      { name: 'Per-part performance (each hook, background, sound scored)', status: 'not built', what: 'Data is recorded; scoring is not.' },
    ],
  },
  {
    title: 'Network, posting and lanes',
    stage: 'Plan stages 7-8 and 11',
    parts: [
      { name: 'Trend layer and timing engine (TCVE)', status: 'not built', what: 'Is now the right moment for this reel?' },
      { name: 'Automated posting and the portfolio scheduler', status: 'not built', what: 'You post by hand for now. Suggested order: YouTube, then Instagram, each reel after you approve it. TikTok stays by hand, because its rules don’t accept tools like this one.' },
      { name: 'TikTok, YouTube Shorts and Instagram Reels as one network', status: 'later', what: 'Posting starts on one platform first. How much to tailor for each is still open: probably one reel with light changes, and separate versions only where results differ.' },
      { name: 'Trial reels', status: 'not built', what: 'Test ideas on people who don’t follow the page.' },
      { name: 'Comment-to-message', status: 'not built', what: 'Someone comments a word and gets a message back. Useful once there is an audience.' },
      { name: 'Lane B: the side clipper (clips from long-form)', status: 'not built', what: 'Rights-aware clip allocator across pages.' },
      { name: 'Markets and languages (localisation)', status: 'not built', what: 'Same idea adapted per country, language and platform.' },
      { name: 'Facts check before a reel is made', status: 'unchecked', what: 'In tests it caught 11 of 14 wrong facts, but doubted 3 of 14 true ones and wrongly stopped reel 48. That is fixed, not tried on a real reel yet. Check comic trivia yourself before posting.' },
      { name: 'Optional facts check', status: 'not built', what: 'A switch to turn it off. Suggested: on by default, with food safety always checked.' },
      { name: 'Facts check for Quick Reel and for words added in drawings', status: 'not built', what: 'Weak spot: neither is checked today, and quiz answers spread over two lines can slip through.' },
      { name: 'Live news, trends and events in scripts', status: 'not built', what: 'Scripts for any page know what is happening now. Suggested: only when it fits the page, with dated sources.' },
      { name: 'Information / entertainment halves', status: 'not built', what: 'Information pages need sources for every claim (Pip’s pages carry this warning).' },
    ],
  },
  {
    title: 'The product and money',
    stage: 'Plan stage 12',
    parts: [
      { name: 'Quick Reel: hook-first interactive maker (seed of the product)', status: 'unchecked', what: 'Its own tab, unchanged. It has no real voice yet, because it needs switching to the narrator the other reels use.', where: '/make' },
      { name: 'Interactive reel creation app for other people', status: 'later', what: 'A separate startup, once the network earns.' },
      { name: 'Monetisation (affiliates, own products, sponsors, disclosed)', status: 'later', what: 'Once the network earns attention.' },
    ],
  },
  {
    title: 'Parked ideas (from ChatGPT, not commitments)',
    parts: [
      { name: 'Narrative State Engine (pages as evolving worlds)', status: 'parked', what: 'The first part, storylines that come back, is in Routine posts above. Rivals and guests come with the NPC network.' },
      { name: 'Synthetic audience testing', status: 'parked', what: 'Only once real data can calibrate it.' },
      { name: 'Reality Distillation (tiny realism patterns)', status: 'parked', what: 'Timings would have to be learned from real reels.' },
    ],
  },
];

const BADGE: Record<Status, { label: string; tone: string }> = {
  works: { label: 'Works', tone: 'approved' },
  unchecked: { label: 'Built, not checked yet', tone: 'neutral' },
  'working on': { label: 'Being worked on', tone: 'draft' },
  partly: { label: 'Partly built', tone: 'neutral' },
  'not built': { label: 'Not built yet', tone: 'neutral' },
  later: { label: 'Later', tone: 'retired' },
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
        subtitle="Every part of the full plan, where it lives in the app, and how far along it is. “Works” means it was seen working in a real test reel or in the app; “Built, not checked yet” means nobody has confirmed it does its job. Updated 26 December 2026."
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
                    <div className={cn('flex items-start gap-3 py-2.5', ['not built', 'later', 'parked'].includes(p.status) ? 'opacity-60' : '')}>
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
