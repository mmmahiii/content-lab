import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { expect, it } from 'vitest';
import { StickerView } from './Stickers';
import { subjectIcons } from './SubjectIcons';

it('renders original drawings and custom silhouettes through the sticker view', () => {
  const render = (sticker: string) =>
    renderToStaticMarkup(
      <StickerView
        layer={{ kind: 'sticker', sticker, x: 100, y: 100, size: 160, effect: 'none' }}
        t={1}
        sceneSeconds={3}
        index={0}
        seed="test"
      />,
    );
  const path = 'M10 10L190 190H10Z';
  expect(render('outline:' + path)).toContain(path);
  for (const key of Object.keys(subjectIcons)) {
    expect(render(key)).toContain('<path');
    expect(render(key)).not.toEqual(render('star'));
  }
});
