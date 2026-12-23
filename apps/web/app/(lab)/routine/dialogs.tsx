'use client';

import { Loader2, Wand2 } from 'lucide-react';
import { useState } from 'react';

import { Field, Modal, inputClass } from '@/components/lab/ui';
import { Button } from '@/components/ui/button';
import { useToast } from '@/components/ui/toast';
import { REEL_KIND_LABELS, sendJson } from '@/lib/factory';
import type { PlannedPost, RoutineView, Storyline } from '@/lib/routine';
import type { CreationKind, TopicIdea, TopicIdeasResponse } from '@/lib/studio';

import type { Act } from './routine-view';

export function PostDialog({
  post,
  view,
  act,
  onClose,
}: {
  post: PlannedPost | null;
  view: RoutineView;
  act: Act;
  onClose: () => void;
}) {
  const notify = useToast();
  const [topic, setTopic] = useState(post?.topic ?? '');
  const [picture, setPicture] = useState(post?.first_picture ?? '');
  const [storyId, setStoryId] = useState(post?.storyline_id ?? '');
  const [thisTime, setThisTime] = useState(post?.this_time ?? '');
  const [kind, setKind] = useState<CreationKind>(post?.kind ?? view.settings.kinds[0]);
  const [template, setTemplate] = useState(post?.template_id ?? '');
  const [day, setDay] = useState(post?.only_on ?? '');
  const [ideas, setIdeas] = useState<TopicIdea[]>([]);
  const [seen, setSeen] = useState<string[]>([]);
  const [thinking, setThinking] = useState(false);
  const [saving, setSaving] = useState(false);

  async function think() {
    setThinking(true);
    try {
      const out = await sendJson<TopicIdeasResponse>('/studio/topic', 'POST', {
        page_id: view.page.id,
        kinds: [kind],
        storyline_id: storyId,
        skipped: seen,
      });
      setIdeas(out.ideas);
      setSeen((s) => [...s, ...out.ideas.map((i) => i.topic)].slice(-60));
    } catch (err) {
      notify((err as Error).message, 'danger');
    } finally {
      setThinking(false);
    }
  }

  async function save() {
    setSaving(true);
    const body = {
      topic,
      first_picture: picture,
      storyline_id: storyId || null,
      this_time: storyId ? thisTime : '',
      kind,
      template_id: (kind === 'text' && template) || null,
      only_on: day || null,
    };
    const ok = post
      ? await act(`/routine/posts/${post.id}`, 'PATCH', body, 'Saved')
      : await act(`/routine/${view.page.id}/posts`, 'POST', body, 'Added to the plan');
    setSaving(false);
    if (ok) onClose();
  }

  const stories = view.storylines.filter((s) => s.status === 'active' || s.id === storyId);
  return (
    <Modal open title={post ? 'Change this post' : 'Add your own post'} onClose={onClose}>
      <form
        className="space-y-4"
        onSubmit={(e) => {
          e.preventDefault();
          void save();
        }}
      >
        <Field label="What's it about?">
          <textarea
            rows={2}
            maxLength={200}
            value={topic}
            onChange={(e) => setTopic(e.target.value)}
            className={inputClass}
          />
        </Field>
        <div>
          <Button size="sm" onClick={think} disabled={thinking}>
            {thinking ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <Wand2 className="h-4 w-4" />
            )}
            {thinking ? 'Thinking…' : 'Suggest ideas'}
          </Button>
          <span className="ml-2 text-xs text-fg-subtle">well under 1p</span>
          {ideas.length ? (
            <ul className="mt-2 space-y-1.5">
              {ideas.map((i) => (
                <li key={i.topic}>
                  <button
                    type="button"
                    onClick={() => {
                      setTopic(i.topic);
                      setPicture(i.first_picture);
                      setThisTime('');
                      setIdeas([]);
                    }}
                    className="w-full rounded-xl border border-line px-3 py-2 text-left text-sm hover:border-line-strong"
                  >
                    <span className="font-semibold">{i.topic}</span>
                    <span className="mt-0.5 block text-xs text-fg-subtle">{i.first_picture}</span>
                  </button>
                </li>
              ))}
            </ul>
          ) : null}
        </div>
        <Field label="Could open on (optional)">
          <input
            maxLength={200}
            value={picture}
            onChange={(e) => setPicture(e.target.value)}
            className={inputClass}
          />
        </Field>
        <Field label="Storyline">
          <select
            value={storyId}
            onChange={(e) => setStoryId(e.target.value)}
            className={inputClass}
          >
            <option value="">None, it stands alone</option>
            {stories.map((s) => (
              <option key={s.id} value={s.id}>
                {s.name}
              </option>
            ))}
          </select>
        </Field>
        {storyId ? (
          <Field label="What's new this time (optional)">
            <input
              maxLength={300}
              value={thisTime}
              onChange={(e) => setThisTime(e.target.value)}
              className={inputClass}
            />
          </Field>
        ) : null}
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Kind">
            <select
              value={kind}
              onChange={(e) => setKind(e.target.value as CreationKind)}
              className={inputClass}
            >
              {view.kinds_allowed.map((k) => (
                <option key={k} value={k}>
                  {REEL_KIND_LABELS[k]}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Only on this date (optional)">
            <input
              type="date"
              min={view.today}
              value={day}
              onChange={(e) => setDay(e.target.value)}
              className={inputClass}
            />
          </Field>
        </div>
        {kind === 'text' ? (
          <Field label="Text template">
            <select
              value={template}
              onChange={(e) => setTemplate(e.target.value)}
              className={inputClass}
            >
              <option value="">Let the page choose</option>
              {view.templates.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.name}
                </option>
              ))}
            </select>
          </Field>
        ) : null}
        <div className="flex justify-end gap-2 pt-1">
          <Button size="sm" variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button size="sm" variant="accent" type="submit" disabled={saving || !topic.trim()}>
            {post ? 'Save' : 'Add to the plan'}
          </Button>
        </div>
      </form>
    </Modal>
  );
}

const STORY_FIELDS = [
  ['premise', 'What keeps coming back, and why people would too', 3],
  ['who', 'Who or what is always the same, and how it looks', 3],
  ['direction', 'Where it could go next', 2],
] as const;

export function StorylineDialog({
  story,
  pageId,
  act,
  onClose,
}: {
  story: Storyline | null;
  pageId: string;
  act: Act;
  onClose: () => void;
}) {
  const [name, setName] = useState(story?.name ?? '');
  const [text, setText] = useState({
    premise: story?.premise ?? '',
    who: story?.who ?? '',
    direction: story?.direction ?? '',
  });
  const [saving, setSaving] = useState(false);
  async function save() {
    setSaving(true);
    const body = { name, ...text };
    const ok = story
      ? await act(`/routine/storylines/${story.id}`, 'PATCH', body, 'Saved')
      : await act(`/routine/${pageId}/storylines`, 'POST', body, 'The next plan will use it');
    setSaving(false);
    if (ok) onClose();
  }
  return (
    <Modal
      open
      title={story ? 'Change this storyline' : 'Add your own storyline'}
      onClose={onClose}
    >
      <form
        className="space-y-4"
        onSubmit={(e) => {
          e.preventDefault();
          void save();
        }}
      >
        <Field label="Name">
          <input
            maxLength={80}
            value={name}
            onChange={(e) => setName(e.target.value)}
            className={inputClass}
          />
        </Field>
        {STORY_FIELDS.map(([key, label, rows]) => (
          <Field key={key} label={`${label} (optional)`}>
            <textarea
              rows={rows}
              maxLength={500}
              value={text[key]}
              onChange={(e) => setText({ ...text, [key]: e.target.value })}
              className={inputClass}
            />
          </Field>
        ))}
        <p className="text-xs text-fg-subtle">
          Once you save, the page follows this storyline as you wrote it and won&apos;t rewrite it.
        </p>
        <div className="flex justify-end gap-2">
          <Button size="sm" variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button size="sm" variant="accent" type="submit" disabled={saving || !name.trim()}>
            Save
          </Button>
        </div>
      </form>
    </Modal>
  );
}
