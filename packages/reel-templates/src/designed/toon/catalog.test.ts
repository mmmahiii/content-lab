import path from 'node:path';
import { describe, expect, it } from 'vitest';
import { catalogue } from './catalog';

/**
 * The art director (Python) reads assets/toon/catalog.json to know what can be drawn.
 * After drawing something new, refresh it with: npx vitest run catalog -u
 */
describe('the drawing catalogue', () => {
  it('matches what the factory is told can be drawn', async () => {
    const file = path.resolve(__dirname, '../../../assets/toon/catalog.json');
    await expect(`${JSON.stringify(catalogue(), null, 1)}\n`).toMatchFileSnapshot(file);
    expect(catalogue().places).toContain('kitchen');
  });
});
