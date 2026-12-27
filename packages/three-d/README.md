# Real 3D scenes

Draws an animation reel's scenes as modelled people, animals, things and places, with real light and
a moving camera, in Blender (free, no fee per reel). It is the "Real 3D" animation quality.

How a reel gets here:

1. `packages/reel-templates/src/designed/toon/blocking.ts` works out, from the same design the drawn
   reel uses, where everybody and everything is, what they do and where the camera looks. Everything
   the app can draw comes along as its drawing.
2. `packages/factory/.../reels/modelled.py` finds Blender (or fetches it once), runs
   `src/content_lab_three_d/reel.py` in it, and makes a clip of each scene.
3. The clips take the drawing's place in the finished reel. Words, voice and sounds stay as they are.

What is where in `src/content_lab_three_d`:

- `scene.py`: sets up one planned scene. Start here.
- `drawing.py`: makes any SVG drawing solid. This is why any topic works: nothing has to be modelled
  for it first.
- `people.py`, `wardrobe.py`, `acting.py`: the people, what they wear, how they move.
- `things.py`, `places.py`: what has been modelled by hand, used where it exists.
- `shapes.py`, `paint.py`, `shots.py`, `stage.py`, `film.py`: the building blocks.

`samples/cracked_laptop.py` is a whole story staged by hand on the same parts.

To try it without the app: `node render/blocking.mjs job.json blocking.json` in reel-templates (job:
`{"props", "fps"}`), then `blender --background --python src/content_lab_three_d/reel.py -- job.json`
(job: `{"blocking", "out", "scenes", "engine", "samples", "scale"}`). `pip install bpy` works in place
of Blender where Python's version matches. The tests need it, and are skipped without it.

Not done: rain and snow, broken things (they lie down), arms and legs on things that are characters.
