// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';

import { ConnectReading } from './connect-reading';

const address = 'https://machine.example.ts.net:8444/read-pages';
const changes: string[] = [];
const replace = vi.fn();

function serve(renew = false) {
  let finished = false;
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init?: RequestInit) => {
      const path = url.replace('/api/factory/reading/login', '');
      if (init?.method) changes.push(init.method + path);
      if (path === '/address') return Response.json({ address });
      if (path === '/start') {
        finished = true;
        return Response.json({ url: 'https://www.facebook.com/login', attempt: 'new', address });
      }
      return Response.json({
        app_id: '123456',
        ready: renew || finished,
        connected: renew || finished,
        warning: renew && !finished,
        expires_at: renew || finished ? '2030-02-01T12:00:00Z' : null,
        attempt: finished ? 'new' : 'old',
        result: { ok: true },
      });
    }),
  );
}
beforeEach(() => {
  changes.length = 0;
  replace.mockClear();
  vi.stubGlobal('open', () => ({ location: { replace } }));
  const store = new Map<string, string>();
  vi.stubGlobal('localStorage', {
    getItem: (k: string) => store.get(k),
    setItem: (k: string, v: string) => store.set(k, v),
    removeItem: (k: string) => store.delete(k),
  });
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});
const press = async (name: string) => fireEvent.click(await screen.findByRole('button', { name }));

it('resumes setup and waits for the matching verified result', async () => {
  serve();
  const { unmount } = render(<ConnectReading place="reposts" />);
  await press('Connect reading other pages');
  await press('My Page is linked');
  unmount();
  render(<ConnectReading place="settings" />);
  await press('Connect reading other pages');
  await press('I’ve set this up');
  await screen.findByDisplayValue(address);
  await press('I’ve saved it');
  expect(screen.getByDisplayValue('123456')).toBeTruthy();
  fireEvent.change(screen.getByLabelText(/^Meta app secret/), {
    target: { value: crypto.randomUUID() },
  });
  await press('Save and continue');
  await press('Log in with Facebook');
  await waitFor(() => expect(replace).toHaveBeenCalledOnce());
  expect(screen.queryByText('Connected')).toBeNull();
  await screen.findByText('Connected', {}, { timeout: 4000 });
  expect(changes).toEqual(['POST/address', 'PUT', 'POST/start']);
});

it.each(['today', 'reposts'] as const)('renews with one tap on %s', async (place) => {
  serve(true);
  render(<ConnectReading place={place} />);
  await press('Log in again');
  await waitFor(() => expect(replace).toHaveBeenCalledOnce());
  expect(changes).toEqual(['POST/start']);
  expect(screen.queryByText('Link your Facebook Page to Instagram')).toBeNull();
});
