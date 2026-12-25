/**
 * Light on a drawing. Every shape on the page is swelled into a rounded form, stacked in the
 * order it is painted, and lit: the side away from the light darkens, forms throw shadows on
 * what is behind them and shine where they face the light. Nothing drawn is changed; two sheets
 * are laid over it, one that darkens and one that brightens.
 */
import { boxOf, depthField, fanTriangles, flatten, halves, lineField, lineTriangles, pathOfElement, type Field } from './geometry';
import type { Finish } from './quality';

const [W, H] = [1080, 1920];

export interface Lamp {
  from: -1 | 1;
  /** Colours of the light and of its shadows, 0..1. */
  warm: [number, number, number];
  cool: [number, number, number];
  /** 0 day .. 1 night. */
  dark: number;
  /** Where a person's edge light comes from. */
  rim: [number, number, number];
}

interface Shape {
  m: DOMMatrix;
  tris: [number, number];
  quad: [number, number];
  field: Uploaded | null;
  clip: number;
  /** How far in front of the page it sits, how far it swells and how round it is. */
  lift: number;
  swell: number;
  round: number;
  gloss: number;
}
interface Uploaded { tex: WebGLTexture; box: Field['box']; most: number; used: number }
interface Traced { tris: number[]; field: Field | null; quad: Field['box'] }

const FORM_VS = `#version 300 es
in vec2 p; uniform mat3 m; uniform vec4 box; out vec2 uv;
void main(){ vec3 q = m * vec3(p, 1.0); uv = (p - box.xy) / (box.zw - box.xy);
  gl_Position = vec4(q.x / ${W}.0 * 2.0 - 1.0, 1.0 - q.y / ${H}.0 * 2.0, 0.0, 1.0); }`;
const FORM_FS = `#version 300 es
precision highp float; in vec2 uv; out vec4 o;
uniform sampler2D field; uniform mat2 back; uniform vec4 form; uniform vec4 box; uniform float gloss; uniform float flat_;
// form: lift, swell, how round (px), px per unit
float deep(vec2 at){ return texture(field, at).r; }
void main(){
  if (flat_ > 0.5) { o = vec4(0.0, 0.0, form.x, gloss); return; }
  vec2 cell = 1.0 / vec2(textureSize(field, 0));
  float d = max(deep(uv), 0.0) * form.w;
  float x = clamp(d / form.z, 0.0, 1.0);
  float tall = sqrt(max(1.0 - (1.0 - x) * (1.0 - x), 0.0));
  vec2 g = vec2(deep(uv + vec2(cell.x, 0.0)) - deep(uv - vec2(cell.x, 0.0)), deep(uv + vec2(0.0, cell.y)) - deep(uv - vec2(0.0, cell.y)));
  g /= 2.0 * cell * (box.zw - box.xy);
  g = back * g;                       // the slope as it lies on screen
  float l = length(g); g = l > 1e-4 ? g / l * min(l, 1.0) : vec2(0.0);
  float slope = (1.0 - x) / max(tall, 0.22) * form.y;
  vec3 n = normalize(vec3(-g * slope, 1.0));
  o = vec4(n.xy, form.x + (gloss < 0.3 ? 0.0 : tall * form.z * 0.55 * form.y), gloss); // nothing in the sky throws a shadow on it
}`;
const LIGHT_VS = `#version 300 es
in vec2 p; out vec2 uv; void main(){ uv = p * 0.5 + 0.5; gl_Position = vec4(p, 0.0, 1.0); }`;
const LIGHT_FS = `#version 300 es
precision highp float; in vec2 uv; layout(location=0) out vec4 dark; layout(location=1) out vec4 bright;
uniform sampler2D form; uniform sampler2D thrown; uniform float from; uniform vec3 warm; uniform vec3 cool; uniform vec3 edge; uniform float night;
uniform vec4 k1; // shape, cast, meet, shine
uniform vec4 k2; // tight, rim, pool, rake
const vec2 px = vec2(1.0 / ${W}.0, 1.0 / ${H}.0);
void main(){
  vec4 f = texture(form, uv);
  vec3 n = vec3(f.x, -f.y, 0.0); n.z = sqrt(max(1.0 - dot(n.xy, n.xy), 0.0)); // y up from here
  float h = f.z;
  vec3 key = normalize(vec3(from * 0.62, 0.72, mix(0.72, 0.5, k2.w)));
  float wrap = mix(0.4, 0.12, k2.w);
  float lam = max((dot(n, key) + wrap) / (1.0 + wrap), 0.0) / ((key.z + wrap) / (1.0 + wrap));
  float under = 0.5 - 0.5 * n.y; // faces the floor: the room's own light is weaker there
  float seen = mix(1.0, lam, mix(0.72, 0.8, k2.w)) - 0.16 * under * (1.0 - n.z);
  // Shadows were worked out at half size: smooth their grain over the neighbours that lie as far back as this.
  vec2 spot = uv * vec2(textureSize(thrown, 0)) - 0.5; vec2 low = floor(spot); vec2 part = spot - low;
  vec2 gone = vec2(0.0); float sum = 1e-5;
  for (int i = 0; i < 16; i++) {
    vec2 o = vec2(float(i & 3), float(i >> 2)) - 1.0;
    vec4 s = texelFetch(thrown, clamp(ivec2(low + o), ivec2(0), textureSize(thrown, 0) - 1), 0);
    vec2 w2 = max(1.0 - abs(o - part) / 2.4, 0.0); float w = (w2.x * w2.y + 0.002) / (1.0 + 0.6 * abs(s.b - h));
    gone += s.rg * w; sum += w;
  }
  float hid = gone.x / sum; float near = gone.y / sum;
  float body = mix(1.0, min(seen, 1.0), k1.x);
  float shade_ = body * (1.0 - k1.y * hid) * (1.0 - k1.z * near);
  // A pool of light: strongest up on the lamp's side, falling to the far low corner.
  vec2 c = (uv - vec2(0.5 + from * 0.22, 0.60)) * vec2(1.0, 1.35);
  float pool = smoothstep(0.18, 0.95, length(c));
  shade_ *= 1.0 - k2.z * 0.62 * pool;
  dark = vec4(mix(cool, vec3(1.0), clamp(shade_, 0.0, 1.0)), 1.0);
  vec3 look = vec3(0.0, 0.0, 1.0);
  vec3 half_ = normalize(key + look);
  float sheen = 0.16 * k2.w * pow(max(dot(n, half_), 0.0), 5.0) * smoothstep(0.02, 0.2, 1.0 - n.z) * f.w;
  float shine = pow(max(dot(n, half_), 0.0), k2.x) * smoothstep(0.02, 0.2, 1.0 - n.z) * f.w;
  float lift = max(seen - 1.0, 0.0) * mix(0.26, 0.42, k2.w) * k1.x;
  vec3 back = normalize(vec3(-from * 0.9, 0.25, -0.1));
  float rim = pow(clamp((1.0 - n.z) * 1.15, 0.0, 1.0), 1.5) * (1.0 - smoothstep(0.86, 0.97, 1.0 - n.z)) * max(dot(n, back), 0.0) * step(0.55, f.w);
  vec3 add = warm * (lift + k1.w * shine + sheen) * (1.0 - 0.8 * hid * k1.y) + edge * rim * k2.y;
  add += warm * k2.z * 0.13 * (1.0 - smoothstep(0.0, 0.62, length(c)));
  bright = vec4(add, 1.0);
}`;
const THROWN_FS = `#version 300 es
precision highp float; in vec2 uv; out vec4 o; uniform sampler2D form; uniform float from;
const vec2 px = vec2(1.0 / ${W}.0, 1.0 / ${H}.0);
// Sixteen even steps that repeat every four pixels, so smoothing over four leaves no grain.
float noise(vec2 p){ ivec2 q = ivec2(p) & 3; int v = q.x ^ q.y; return (float(((v & 1) << 3) | ((q.y & 1) << 2) | (v & 2) | (q.y >> 1)) + 0.5) / 16.0; }
void main(){
  float h = texture(form, uv).z;
  float jitter = noise(gl_FragCoord.xy);
  // Shadows thrown on what is behind: walk towards the light and see what stands in the way.
  float hid = 0.0;
  vec2 way = normalize(vec2(from * 0.62, 0.72));
  for (int i = 0; i < 24; i++) {
    float far = (float(i) + 0.4 + jitter) / 24.0; far = 3.0 + 92.0 * far * far;
    float up = texture(form, uv + way * far * px).z - h - far * 0.62;
    hid = max(hid, smoothstep(0.0, 9.0 + far * 0.32, up) * (1.0 - smoothstep(110.0, 210.0, up)) * (1.0 - far / 120.0));
  }
  // The dark where two things meet.
  float near = 0.0;
  for (int i = 0; i < 12; i++) {
    float a = (float(i) + jitter) * 2.39996; float r = 4.0 + 34.0 * sqrt((float(i) + 0.5) / 12.0);
    float up = texture(form, uv + vec2(cos(a), sin(a)) * r * px).z - h;
    near += clamp((up - 2.0) / (r * 0.9), 0.0, 1.0) * (1.0 - smoothstep(60.0, 150.0, up));
  }
  near /= 12.0;
  o = vec4(hid, near, h, 1.0);
}`;
const COPY_FS = `#version 300 es
precision mediump float; in vec2 uv; uniform sampler2D form; out vec4 o; void main(){ o = texture(form, uv); }`;

const SKIP = new Set(['defs', 'clipPath', 'mask', 'linearGradient', 'radialGradient', 'pattern', 'filter', 'style', 'text', 'title']);

class Engine {
  readonly canvas = document.createElement('canvas');
  private readonly gl: WebGL2RenderingContext;
  private readonly form: WebGLProgram;
  private readonly light: WebGLProgram;
  private readonly copy: WebGLProgram;
  private readonly throwing: WebGLProgram;
  private readonly half: WebGLFramebuffer;
  private readonly thrown: WebGLTexture;
  private readonly many: WebGLFramebuffer;
  private readonly one: WebGLFramebuffer;
  private readonly out: WebGLFramebuffer;
  private readonly forms: WebGLTexture;
  private readonly sheets: WebGLTexture[];
  private readonly buffer: WebGLBuffer;
  private readonly page: WebGLBuffer;
  private readonly spots = new Map<string, WebGLUniformLocation | null>();
  private readonly fields = new Map<string, Uploaded>();
  private readonly traces = new Map<string, Traced>();
  private turn = 0;

  constructor() {
    this.canvas.width = W;
    this.canvas.height = H;
    const gl = this.canvas.getContext('webgl2', { alpha: false, antialias: false, preserveDrawingBuffer: true });
    if (!gl || !gl.getExtension('EXT_color_buffer_float')) throw new Error('This browser cannot light a drawing (no WebGL 2)');
    this.gl = gl;
    this.form = this.program(FORM_VS, FORM_FS);
    this.light = this.program(LIGHT_VS, LIGHT_FS);
    this.copy = this.program(LIGHT_VS, COPY_FS);
    this.throwing = this.program(LIGHT_VS, THROWN_FS);
    const samples = Math.min(4, gl.getParameter(gl.MAX_SAMPLES) as number);
    this.many = gl.createFramebuffer()!;
    gl.bindFramebuffer(gl.FRAMEBUFFER, this.many);
    for (const [at, kind] of [[gl.COLOR_ATTACHMENT0, gl.RGBA16F], [gl.DEPTH_STENCIL_ATTACHMENT, gl.DEPTH24_STENCIL8]] as const) {
      const sheet = gl.createRenderbuffer();
      gl.bindRenderbuffer(gl.RENDERBUFFER, sheet);
      gl.renderbufferStorageMultisample(gl.RENDERBUFFER, samples, kind, W, H);
      gl.framebufferRenderbuffer(gl.FRAMEBUFFER, at, gl.RENDERBUFFER, sheet);
    }
    if (gl.checkFramebufferStatus(gl.FRAMEBUFFER) !== gl.FRAMEBUFFER_COMPLETE) throw new Error('This browser cannot light a drawing (no float sheets)');
    this.forms = this.texture(gl.RGBA16F, W, H, gl.RGBA, gl.HALF_FLOAT);
    this.one = this.target([this.forms]);
    this.thrown = this.texture(gl.RGBA16F, W / 2, H / 2, gl.RGBA, gl.HALF_FLOAT);
    this.half = this.target([this.thrown]);
    this.sheets = [0, 1].map(() => this.texture(gl.RGBA8, W, H, gl.RGBA, gl.UNSIGNED_BYTE));
    this.out = this.target(this.sheets);
    this.buffer = gl.createBuffer()!;
    this.page = gl.createBuffer()!;
    gl.bindBuffer(gl.ARRAY_BUFFER, this.page);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
  }

  private program(vs: string, fs: string): WebGLProgram {
    const { gl } = this;
    const p = gl.createProgram()!;
    for (const [kind, text] of [[gl.VERTEX_SHADER, vs], [gl.FRAGMENT_SHADER, fs]] as const) {
      const s = gl.createShader(kind)!;
      gl.shaderSource(s, text);
      gl.compileShader(s);
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s) ?? 'shader');
      gl.attachShader(p, s);
    }
    gl.bindAttribLocation(p, 0, 'p');
    gl.linkProgram(p);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p) ?? 'program');
    return p;
  }
  private texture(inside: number, w: number, h: number, format: number, type: number, data: ArrayBufferView | null = null): WebGLTexture {
    const { gl } = this;
    const t = gl.createTexture()!;
    gl.bindTexture(gl.TEXTURE_2D, t);
    gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1);
    gl.texImage2D(gl.TEXTURE_2D, 0, inside, w, h, 0, format, type, data);
    for (const k of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T]) gl.texParameteri(gl.TEXTURE_2D, k, gl.CLAMP_TO_EDGE);
    for (const k of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_2D, k, gl.LINEAR);
    return t;
  }
  private target(sheets: WebGLTexture[]): WebGLFramebuffer {
    const { gl } = this;
    const f = gl.createFramebuffer()!;
    gl.bindFramebuffer(gl.FRAMEBUFFER, f);
    sheets.forEach((s, i) => gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0 + i, gl.TEXTURE_2D, s, 0));
    gl.drawBuffers(sheets.map((_, i) => gl.COLOR_ATTACHMENT0 + i));
    return f;
  }
  private at(p: WebGLProgram, name: string): WebGLUniformLocation | null {
    const key = `${p === this.form ? 'f' : p === this.light ? 'l' : 't'}${name}`;
    if (!this.spots.has(key)) this.spots.set(key, this.gl.getUniformLocation(p, name));
    return this.spots.get(key)!;
  }

  /** A shape's triangles and its depth. The same shape in the next frame is not worked out again. */
  private trace(d: string, width: number, scale: number, flat: boolean): Traced {
    const near = 2 ** (Math.round(Math.log2(scale) * 2) / 2); // a slow zoom keeps the same tracing
    const key = `${near}|${width}|${flat ? 1 : 0}|${d}`;
    let made = this.traces.get(key);
    if (made) this.traces.delete(key);
    else {
      const polys = flatten(d, 9 / near);
      const box = boxOf(polys, width / 2);
      const [w, h] = [box.x1 - box.x0, box.y1 - box.y0];
      let field: Field | null = null;
      if (!flat && polys.length && w > 0 && h > 0) {
        const cell = Math.max(Math.min(Math.max(w, h) / 34, Math.min(w, h) / 9), 1.6 / near, Math.sqrt((w * h) / 4200));
        field = width ? lineField(polys, width, Math.min(cell, width / 5)) : depthField(polys, cell);
      }
      made = { tris: width ? lineTriangles(polys, width) : fanTriangles(polys), field, quad: field?.box ?? box };
    }
    this.traces.set(key, made);
    return made;
  }
  private upload(key: string, field: Field): Uploaded {
    const { gl } = this;
    let kept = this.fields.get(key);
    if (!kept) {
      kept = { tex: this.texture(gl.R16F, field.w, field.h, gl.RED, gl.HALF_FLOAT, halves(field.data)), box: field.box, most: field.most, used: 0 };
      this.fields.set(key, kept);
    }
    kept.used = this.turn;
    return kept;
  }

  /** Everything solid drawn inside `root`, in the order it is painted. */
  private read(root: HTMLElement, finish: Finish, verts: number[]): { shapes: Shape[]; clips: Array<{ m: DOMMatrix; tris: [number, number] }> } {
    const shapes: Shape[] = [];
    const clips: Array<{ m: DOMMatrix; tris: [number, number] }> = [];
    const clipOf = new Map<string, number>();
    const frame = root.getBoundingClientRect();
    const fit = new DOMMatrix().scale(W / frame.width, H / frame.height).translate(-frame.left, -frame.top);
    const push = (tris: number[]): [number, number] => {
      const from = verts.length / 2;
      for (const v of tris) verts.push(v);
      return [from, tris.length / 2];
    };
    let n = 0;
    let part = 0;
    let sky = false;
    // data-shade: shading drawn by hand. data-ink: lines, eyes, the sun, snow: paint, with no form of its own.
    const visit = (el: Element, seen: number, clip: number, far: boolean, fill: string | null, stroke: string | null, wide: number): void => {
      if (SKIP.has(el.tagName) || el.hasAttribute('data-shade') || el.hasAttribute('data-ink')) return;
      const css = (el as HTMLElement | SVGElement).style;
      if (css?.display === 'none') return;
      const own = parseFloat(css?.opacity || el.getAttribute('opacity') || '1');
      const shown = seen * (Number.isFinite(own) ? own : 1);
      if (shown < 0.88) return; // glass, shadows and shading are laid over a shape, not shapes
      const depth = el.getAttribute('data-plane');
      if (depth !== null) {
        far = Number(depth) < 1;
        sky = Number(depth) <= 0.32;
        part = Number(depth) < 1 ? Number(depth) * 40 - 40 : Number(depth) > 1.01 ? 260 : 60;
        n = 0;
      }
      if (el.hasAttribute('data-item')) {
        part = 100 + Math.min(Number(el.getAttribute('data-item')) * 34, 150);
        n = 0;
      }
      fill = el.getAttribute('fill') ?? fill;
      stroke = el.getAttribute('stroke') ?? stroke;
      wide = parseFloat(el.getAttribute('stroke-width') ?? '') || wide;
      const cut = /url\("?#([^")]+)"?\)/.exec(el.getAttribute('clip-path') ?? '')?.[1];
      if (cut && el instanceof SVGGraphicsElement) {
        const id = `${cut}|${el.getScreenCTM()?.e.toFixed(1)}`;
        if (!clipOf.has(id)) {
          const shape = document.getElementById(cut)?.firstElementChild;
          const m = el.getScreenCTM();
          if (shape && m) {
            const own_ = (shape as SVGGraphicsElement).transform?.baseVal.consolidate()?.matrix;
            const at = fit.multiply(DOMMatrix.fromMatrix(m));
            clips.push({ m: own_ ? at.multiply(DOMMatrix.fromMatrix(own_)) : at, tris: push(fanTriangles(flatten(pathOfElement(shape), 12))) });
            clipOf.set(id, clips.length - 1);
          }
        }
        clip = clipOf.get(id) ?? clip;
      }
      const d = el instanceof SVGGeometryElement ? pathOfElement(el) : '';
      if (d) {
        const clear = /^rgba\(.*,\s*([\d.]+)\)$/.exec(fill ?? '')?.[1]; // glass
        const filled = fill !== 'none' && !fill?.startsWith('url') && Number(clear ?? 1) >= 0.8 && (parseFloat(el.getAttribute('fill-opacity') ?? '1') || 0) >= 0.8;
        const ctm = (el as SVGGraphicsElement).getScreenCTM();
        if (!ctm) return;
        const m = fit.multiply(DOMMatrix.fromMatrix(ctm));
        const scale = Math.sqrt(Math.abs(m.a * m.d - m.b * m.c));
        const thick = !filled && stroke && stroke !== 'none' && wide * scale >= 11;
        if (scale < 0.02 || (!filled && !thick)) return;
        const line = thick ? wide : 0;
        let traced = this.trace(d, line, scale, false);
        const b = traced.quad;
        const [w, h] = [(b.x1 - b.x0) * scale, (b.y1 - b.y0) * scale];
        const big = w * h > 900_000;
        if (Math.min(w, h) < 9) return;
        if (big) traced = this.trace(d, line, scale, true);
        if (!traced.tris.length) return;
        // Anything wholly off the page.
        const corners = [[b.x0, b.y0], [b.x1, b.y0], [b.x0, b.y1], [b.x1, b.y1]].map(([x, y]) => m.transformPoint({ x: x!, y: y! }));
        if (corners.every((c) => c.x < -100) || corners.every((c) => c.x > W + 100) || corners.every((c) => c.y < -100) || corners.every((c) => c.y > H + 100)) return;
        const q = traced.quad;
        const round = Math.min(far ? finish.farRound : finish.round, Math.max(2, (traced.field?.most ?? 0) * scale));
        n++;
        shapes.push({
          m,
          tris: push(traced.tris),
          quad: push([q.x0, q.y0, q.x1, q.y0, q.x0, q.y1, q.x0, q.y1, q.x1, q.y0, q.x1, q.y1]),
          field: traced.field ? this.upload(`${line}|${Math.round(Math.log2(scale) * 2)}|${d}`, traced.field) : null,
          clip,
          lift: part + (big || sky ? 0 : (far ? 16 : 0) + Math.min(n * 0.5, 40)),
          swell: (far ? finish.farSwell : finish.swell) * Math.min(1, 0.35 + round / 18), // a button is not a ball
          round,
          gloss: sky ? 0.25 : far ? 0.5 : 1,
        });
        return;
      }
      for (let c = el.firstElementChild; c; c = c.nextElementSibling) visit(c, shown, clip, far, fill, stroke, wide);
    };
    visit(root, 1, -1, true, null, null, 1);
    return { shapes, clips };
  }

  /** Work out the light on everything inside `root` and paint the two sheets. */
  draw(root: HTMLElement, finish: Finish, lamp: Lamp, sheets: [HTMLCanvasElement, HTMLCanvasElement]): void {
    const { gl } = this;
    this.turn++;
    const verts: number[] = [];
    const { shapes, clips } = this.read(root, finish, verts);
    gl.viewport(0, 0, W, H);
    gl.bindFramebuffer(gl.FRAMEBUFFER, this.many);
    gl.disable(gl.BLEND);
    gl.enable(gl.STENCIL_TEST);
    gl.stencilMask(0xff);
    gl.colorMask(true, true, true, true);
    gl.clearColor(0, 0, -60, 0);
    gl.clearStencil(0);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.STENCIL_BUFFER_BIT);
    gl.useProgram(this.form);
    gl.bindBuffer(gl.ARRAY_BUFFER, this.buffer);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(verts), gl.STREAM_DRAW);
    gl.enableVertexAttribArray(0);
    gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
    gl.activeTexture(gl.TEXTURE0);
    const place = (m: DOMMatrix) => gl.uniformMatrix3fv(this.at(this.form, 'm'), false, [m.a, m.b, 0, m.c, m.d, 0, m.e, m.f, 1]);
    const stencilled = (c: { m: DOMMatrix; tris: [number, number] }) => {
      gl.colorMask(false, false, false, false);
      gl.stencilMask(0x80);
      gl.stencilFunc(gl.ALWAYS, 0, 0xff);
      gl.stencilOp(gl.KEEP, gl.KEEP, gl.INVERT);
      place(c.m);
      gl.drawArrays(gl.TRIANGLES, ...c.tris);
    };
    let clip = -1;
    for (const s of shapes) {
      if (s.clip !== clip) {
        if (clip >= 0) stencilled(clips[clip]!); // drawn twice, it is gone again
        clip = s.clip;
        if (clip >= 0) stencilled(clips[clip]!);
      }
      place(s.m);
      // Count the outline's windings, then paint where they don't cancel out.
      gl.colorMask(false, false, false, false);
      gl.stencilMask(0x7f);
      gl.stencilFunc(gl.ALWAYS, 0, 0xff);
      gl.stencilOpSeparate(gl.FRONT, gl.KEEP, gl.KEEP, gl.INCR_WRAP);
      gl.stencilOpSeparate(gl.BACK, gl.KEEP, gl.KEEP, gl.DECR_WRAP);
      gl.drawArrays(gl.TRIANGLES, ...s.tris);
      gl.colorMask(true, true, true, true);
      gl.stencilFunc(gl.LESS, clip >= 0 ? 0x80 : 0, clip >= 0 ? 0xff : 0x7f);
      gl.stencilOp(gl.ZERO, gl.ZERO, gl.ZERO);
      const { a, b, c, d } = s.m;
      const det = a * d - b * c;
      const size = Math.sqrt(Math.abs(det));
      gl.uniform1f(this.at(this.form, 'flat_'), s.field ? 0 : 1);
      if (s.field) {
        gl.bindTexture(gl.TEXTURE_2D, s.field.tex);
        gl.uniform4f(this.at(this.form, 'box'), s.field.box.x0, s.field.box.y0, s.field.box.x1, s.field.box.y1);
        // Slopes turn with the inverse, transposed.
        gl.uniformMatrix2fv(this.at(this.form, 'back'), false, [(d / det) * size, (-c / det) * size, (-b / det) * size, (a / det) * size]);
      }
      gl.uniform4f(this.at(this.form, 'form'), s.lift, s.swell, s.round, size);
      gl.uniform1f(this.at(this.form, 'gloss'), s.gloss);
      gl.drawArrays(gl.TRIANGLES, ...s.quad);
    }
    gl.disable(gl.STENCIL_TEST);
    gl.bindFramebuffer(gl.READ_FRAMEBUFFER, this.many);
    gl.bindFramebuffer(gl.DRAW_FRAMEBUFFER, this.one);
    gl.blitFramebuffer(0, 0, W, H, 0, 0, W, H, gl.COLOR_BUFFER_BIT, gl.NEAREST);

    gl.bindBuffer(gl.ARRAY_BUFFER, this.page);
    gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
    gl.bindTexture(gl.TEXTURE_2D, this.forms);
    gl.bindFramebuffer(gl.FRAMEBUFFER, this.half);
    gl.viewport(0, 0, W / 2, H / 2);
    gl.useProgram(this.throwing);
    gl.uniform1f(this.at(this.throwing, 'from'), lamp.from);
    gl.drawArrays(gl.TRIANGLES, 0, 3);

    gl.bindFramebuffer(gl.FRAMEBUFFER, this.out);
    gl.viewport(0, 0, W, H);
    gl.useProgram(this.light);
    gl.uniform1i(this.at(this.light, 'thrown'), 1);
    gl.activeTexture(gl.TEXTURE1);
    gl.bindTexture(gl.TEXTURE_2D, this.thrown);
    gl.activeTexture(gl.TEXTURE0);
    const set = (name: string) => this.at(this.light, name);
    gl.uniform1f(set('from'), lamp.from);
    gl.uniform3f(set('warm'), ...lamp.warm);
    gl.uniform3f(set('cool'), ...lamp.cool);
    gl.uniform3f(set('edge'), ...lamp.rim);
    gl.uniform1f(set('night'), lamp.dark);
    gl.uniform4f(set('k1'), finish.shape, finish.cast, finish.meet, finish.shine);
    gl.uniform4f(set('k2'), finish.tight, finish.rim, finish.pool, finish.rake);
    gl.drawArrays(gl.TRIANGLES, 0, 3);

    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    gl.useProgram(this.copy);
    sheets.forEach((sheet, i) => {
      gl.bindTexture(gl.TEXTURE_2D, this.sheets[i]!);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
      sheet.getContext('2d', { alpha: false })!.drawImage(this.canvas, 0, 0);
    });
    this.forget();
  }

  /** Limbs are a new shape every frame: keep only what was drawn lately. */
  private forget(): void {
    for (const [key, f] of this.fields)
      if (f.used < this.turn - 2) {
        this.gl.deleteTexture(f.tex);
        this.fields.delete(key);
      }
    for (const key of this.traces.keys()) {
      if (this.traces.size <= 3000) break;
      this.traces.delete(key);
    }
  }
}

let engine: Engine | undefined;
export const lightEngine = (): Engine => (engine ??= new Engine());
