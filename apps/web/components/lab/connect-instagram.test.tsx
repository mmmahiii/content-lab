// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';

import { ConnectInstagram, stepsFor } from './connect-instagram';

const APP = '793602970054724';
const page = { page_id: 'PAGE_007', handle: '@pan', connected: false, can_post: false };
const bare = {
  ready: false,
  app_id: '',
  address: '',
  meta_app: '',
  results: {} as Record<string, unknown>,
};
let login = { ...bare };
let sent: [string, string, unknown][] = [];

function serve(own = page) {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, options?: RequestInit) => {
      const path = url.replace('/api/factory', '');
      const body = options?.body ? JSON.parse(String(options.body)) : null;
      if (options?.method && options.method !== 'GET') sent.push([options.method, path, body]);
      if (path === '/instagram/login/app') login = { ...login, meta_app: APP };
      if (path === '/instagram/login/address')
        login = { ...login, address: 'https://x.ts.net:8444/instagram' };
      if (path === '/instagram/login' && options?.method === 'PUT')
        login = { ...login, ready: true, app_id: body.app_id };
      if (path.includes('/login/start/')) {
        login = { ...login, results: {} };
        return Response.json({ url: 'https://www.instagram.com/oauth' });
      }
      if (
        path === '/instagram/login/finish' ||
        (options?.method === 'PUT' && path.startsWith('/instagram/pages/'))
      )
        return Response.json({ pages: [{ ...own, connected: true, can_post: true }] });
      if (path.startsWith('/instagram/login')) return Response.json(login);
      return Response.json({ pages: [own] });
    }),
  );
}

const press = (name: string | RegExp) => fireEvent.click(screen.getByRole('button', { name }));
const link = (name: string) => screen.getByRole('link', { name }).getAttribute('href');

beforeEach(() => {
  login = { ...bare };
  sent = [];
  // A plain in-memory store: this test environment has none.
  const kept = new Map<string, string>();
  Object.defineProperty(window, 'localStorage', {
    configurable: true,
    value: {
      getItem: (k: string) => kept.get(k) ?? null,
      setItem: (k: string, v: string) => kept.set(k, v),
      removeItem: (k: string) => kept.delete(k),
    },
  });
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it('only asks for what is missing', () => {
  const ready = { ...bare, ready: true, results: {} };
  expect(stepsFor({ ...bare, results: {} }, false)).toHaveLength(6);
  expect(stepsFor(ready, false)).toEqual(['invite', 'accept', 'login']);
  expect(stepsFor(ready, true)).toEqual(['login']);
});

it('walks a new page from nothing to connected', async () => {
  serve();
  render(<ConnectInstagram page="PAGE_007" onClose={() => {}} />);
  await screen.findByText(/Step 1 of 6/);
  fireEvent.change(screen.getByLabelText('Address of your app’s page'), {
    target: { value: `https://developers.facebook.com/apps/${APP}/dashboard/` },
  });
  press('Next');
  await screen.findByDisplayValue('https://x.ts.net:8444/instagram');
  expect(link('Open the right page on Meta')).toContain(`/apps/${APP}/use_cases/`);
  press('I’ve saved it');
  fireEvent.change(screen.getByLabelText('Instagram app ID'), { target: { value: '123456' } });
  fireEvent.change(screen.getByLabelText(/^Instagram app secret/), { target: { value: 's3' } });
  press('Save and continue');
  await screen.findByText('Invite the account');
  expect(link('Open the right page on Meta')).toBe(
    `https://developers.facebook.com/apps/${APP}/roles/roles/`,
  );
  expect(screen.getByDisplayValue('pan')).toBeTruthy();
  press('I’ve added it');
  press('I’ve accepted it');
  fireEvent.click(await screen.findByRole('link', { name: 'Log in to Instagram' }));
  login = { ...login, results: { PAGE_007: { ok: true, can_post: true } } };
  await screen.findByText(/@pan is connected/, {}, { timeout: 4000 });
  expect(sent).toContainEqual(['PUT', '/instagram/login', { app_id: '123456', secret: 's3' }]);
});

it('says what went wrong, lets you try again and takes a pasted address', async () => {
  login = { ...bare, ready: true };
  serve({ ...page, connected: true });
  render(<ConnectInstagram page="PAGE_007" onClose={() => {}} />);
  fireEvent.click(await screen.findByRole('link', { name: 'Log in to Instagram' }));
  login = { ...login, results: { PAGE_007: { ok: false, message: 'Not allowed.' } } };
  await screen.findByText('Not allowed.', {}, { timeout: 4000 });
  fireEvent.click(await screen.findByRole('link', { name: 'Log in to Instagram' }));
  expect(screen.queryByText('Not allowed.')).toBeNull(); // the old answer isn't shown twice
  const address = 'https://x.ts.net:8444/instagram?code=a&state=b';
  fireEvent.change(screen.getByLabelText('Address or token'), { target: { value: address } });
  press('Use this');
  await screen.findByText(/@pan is connected/);
  expect(sent).toContainEqual(['POST', '/instagram/login/finish', { address }]);
});

it('takes a token without any of the setup', async () => {
  serve();
  render(<ConnectInstagram page="PAGE_007" onClose={() => {}} />);
  await screen.findByText(/Step 1 of 6/);
  fireEvent.change(screen.getByLabelText('Address or token'), { target: { value: 'tok' } });
  press('Use this');
  await screen.findByText(/@pan is connected/);
  expect(sent).toEqual([['PUT', '/instagram/pages/PAGE_007', { token: 'tok' }]]);
});
