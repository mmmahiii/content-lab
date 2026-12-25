import { afterEach, describe, expect, it, vi } from 'vitest';
// @ts-expect-error plain JavaScript, shared with the render script
import { isRealChip, openBrowser, tabs, tooSlow } from './machine.mjs';

const INTEL = 'ANGLE (Intel, Intel(R) UHD Graphics (0x00009B41) Direct3D11 vs_5_0 ps_5_0, D3D11)';
const PRETEND = 'ANGLE (Google, Vulkan 1.3.0 (SwiftShader Device (Subzero) (0x0000C0DE)), SwiftShader driver)';

function renderer(name: string | Error) {
  const opened: { gl?: string; closed: boolean }[] = [];
  return {
    opened,
    openBrowser: async (_: string, options: { chromiumOptions: { gl?: string } }) => {
      const browser = { gl: options.chromiumOptions.gl, closed: false };
      opened.push(browser);
      return {
        newPage: async () => {
          if (name instanceof Error) throw name;
          return { evaluate: async () => name, close: async () => undefined };
        },
        close: async () => {
          browser.closed = true;
        },
      };
    },
  };
}

const platform = (value: string) => vi.spyOn(process, 'platform', 'get').mockReturnValue(value as NodeJS.Platform);

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllEnvs();
});

describe('drawing on this computer', () => {
  it('knows a real graphics chip from a pretend one', () => {
    expect(isRealChip(INTEL)).toBe(true);
    for (const name of [PRETEND, 'ANGLE (Microsoft, Microsoft Basic Render Driver Direct3D11)', '']) expect(isRealChip(name)).toBe(false);
  });

  it('uses the tabs that measured fastest', () => {
    expect(tabs('Intel', 8, NaN)).toBe(2);
    expect(tabs('', 8, NaN)).toBe(4);
    expect(tabs('', 4, NaN)).toBe(3);
    expect(tabs('', 2, NaN)).toBe(1);
    expect(tabs('Intel', 32, NaN)).toBe(4);
    expect(tabs('', 8, 6)).toBe(6);
  });

  it('draws on the chip when there is one', async () => {
    platform('win32');
    const r = renderer(INTEL);
    expect(await openBrowser(r, null)).toMatchObject({ chip: INTEL, chromiumOptions: { gl: 'angle' } });
    expect(r.opened).toEqual([{ gl: 'angle', closed: false }]);
  });

  it.each([['pretend graphics', PRETEND], ['a chip it cannot ask', new Error('no page')]])('falls back to the processor with %s', async (_, name) => {
    platform('win32');
    const r = renderer(name);
    expect((await openBrowser(r, null)).chip).toBe('');
    expect(r.opened).toEqual([{ gl: 'angle', closed: true }, { gl: undefined, closed: false }]);
  });

  it('stays on the processor when asked to, and on servers', async () => {
    platform('win32');
    expect((await openBrowser(renderer(INTEL), null, { chip: false })).chip).toBe('');
    vi.stubEnv('CONTENT_LAB_GRAPHICS', 'off');
    expect((await openBrowser(renderer(INTEL), null)).chip).toBe('');
    vi.unstubAllEnvs();
    platform('linux');
    expect((await openBrowser(renderer(INTEL), null)).chip).toBe('');
  });
});

it('keeps a higher quality movie to computers with a graphics chip', () => {
  const movie = { props: { quality: '3d' } };
  expect(tooSlow(movie, '')).toContain('needs a graphics chip');
  expect(tooSlow(movie, INTEL)).toBe('');
  expect(tooSlow({ props: {} }, '')).toBe('');
  expect(tooSlow({ ...movie, stills: [] }, '')).toBe('');
  expect(tooSlow({ ...movie, slow: true }, '')).toBe('');
});
