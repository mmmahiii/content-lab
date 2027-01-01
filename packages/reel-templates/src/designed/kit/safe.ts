/**
 * Runs drawing code that an AI wrote after looking at somebody's video.
 *
 * What is written in that video could have talked the AI into anything, so its code is never run as it
 * comes. It is parsed, everything but plain arithmetic, data and functions is refused, and it is
 * written out again with every name renamed (`window` becomes `k_window`, which doesn't exist). All it
 * can reach is what is handed to it: the pen, numbers and lists. Every loop and function counts
 * towards a limit, so it can't hang either.
 */
import { parse } from 'acorn';

type Node = { type: string; start: number; end: number; [k: string]: unknown };

export class KitError extends Error {}

const ALLOWED = new Set(
  (
    'Program FunctionDeclaration FunctionExpression ArrowFunctionExpression VariableDeclaration VariableDeclarator ' +
    'BlockStatement ExpressionStatement ReturnStatement IfStatement ForStatement ForOfStatement ForInStatement ' +
    'WhileStatement DoWhileStatement BreakStatement ContinueStatement SwitchStatement SwitchCase EmptyStatement ' +
    'Identifier Literal TemplateLiteral TemplateElement ArrayExpression ObjectExpression Property SpreadElement ' +
    'RestElement ArrayPattern ObjectPattern AssignmentPattern UnaryExpression UpdateExpression BinaryExpression ' +
    'LogicalExpression AssignmentExpression ConditionalExpression CallExpression MemberExpression ' +
    'SequenceExpression ChainExpression NewExpression ThrowStatement'
  ).split(' '),
);
const LOOPS = new Set([
  'ForStatement',
  'ForOfStatement',
  'ForInStatement',
  'WhileStatement',
  'DoWhileStatement',
]);
const FUNCTIONS = new Set(['FunctionDeclaration', 'FunctionExpression', 'ArrowFunctionExpression']);
/** Ways from a value to the code that made it, and from there to everything. */
const BARRED =
  /^(constructor|prototype|__.*__|call|apply|bind|caller|callee|arguments|repeat|padStart|padEnd)$/;

const isNode = (v: unknown): v is Node =>
  !!v && typeof v === 'object' && typeof (v as Node).type === 'string';

/** The same code, unable to reach anything but its parameters. Throws a KitError in plain words. */
export function tamed(source: string): string {
  let tree: Node;
  try {
    tree = parse(source, { ecmaVersion: 2022, sourceType: 'script' }) as unknown as Node;
  } catch (e) {
    throw new KitError(`it isn't valid JavaScript: ${(e as Error).message}`);
  }
  const no = (n: Node, what: string): never => {
    const line = source.slice(0, n.start).split('\n').length;
    throw new KitError(
      `line ${line}: ${what} (${source.slice(n.start, n.start + 60).replace(/\s+/g, ' ')})`,
    );
  };
  const named = (n: Node, name: string) => {
    if (BARRED.test(name)) no(n, `"${name}" can't be used`);
  };
  const spliced = (n: Node, parts: Node[]): string => {
    let out = '';
    let at = n.start;
    for (const c of parts.filter(Boolean).sort((a, b) => a.start - b.start)) {
      out += source.slice(at, c.start) + written(c);
      at = c.end;
    }
    return out + source.slice(at, n.end);
  };
  const children = (n: Node): Node[] =>
    Object.entries(n).flatMap(([, v]) =>
      Array.isArray(v) ? v.filter(isNode) : isNode(v) ? [v] : [],
    );

  function written(n: Node): string {
    if (!ALLOWED.has(n.type)) no(n, `${n.type} isn't allowed`);
    if (n.async || n.generator || n.await) no(n, "async and generators aren't allowed");
    switch (n.type) {
      case 'Identifier':
        return `k_${n.name as string}`;
      case 'Literal':
        if (n.regex || n.bigint) no(n, "regular expressions and big integers aren't allowed");
        return source.slice(n.start, n.end);
      case 'MemberExpression': {
        const [of, key] = [n.object as Node, n.property as Node];
        const between = source.slice(of.end, key.start);
        if (!n.computed) {
          if (key.type !== 'Identifier') no(n, "private names aren't allowed");
          named(n, key.name as string);
          return source.slice(n.start, of.start) + written(of) + between + (key.name as string);
        }
        return `${source.slice(n.start, of.start)}${written(of)}${between}k$key(${written(key)})${source.slice(key.end, n.end)}`;
      }
      case 'Property': {
        const [key, value] = [n.key as Node, n.value as Node];
        if (n.kind !== 'init' || n.method) no(n, 'write the function as name: (a) => ...');
        if (n.computed) return `[k$key(${written(key)})]:${written(value)}`;
        const name = String(key.type === 'Identifier' ? key.name : key.value);
        named(n, name);
        return `${JSON.stringify(name)}:${written(value)}`;
      }
      case 'NewExpression': {
        const of = n.callee as Node;
        if (of.type !== 'Identifier' || !/^(Array|Map|Set)$/.test(of.name as string))
          no(n, 'only new Array, Map and Set');
        return spliced(n, children(n));
      }
      case 'BreakStatement':
      case 'ContinueStatement':
        if (n.label) no(n, "labels aren't allowed");
        return source.slice(n.start, n.end);
    }
    if (LOOPS.has(n.type) || FUNCTIONS.has(n.type)) {
      const body = n.body as Node;
      const parts = children(n);
      const all = parts.filter((c) => c !== body);
      let out = '';
      let at = n.start;
      for (const c of [...all, body].sort((a, b) => a.start - b.start)) {
        out += source.slice(at, c.start);
        const inner = written(c);
        if (c !== body) out += inner;
        else if (body.type === 'BlockStatement') out += `{k$tick();${inner.slice(1)}`;
        else if (n.type === 'ArrowFunctionExpression') out += `(k$tick(),${inner})`;
        else out += `{k$tick();${inner}}`;
        at = c.end;
      }
      return out + source.slice(at, n.end);
    }
    return spliced(n, children(n));
  }
  return written(tree);
}

const MOST_STEPS = 6_000_000;

const plain = {
  // Functions, not arrows: the code may write `new Array(3)`.
  Array: Object.assign(
    function (...of: unknown[]) {
      if (of.length !== 1 || typeof of[0] !== 'number') return of;
      if (of[0] > 200_000) throw new KitError('a list of more than 200,000');
      return new Array(of[0]);
    },
    {
      from: (a: ArrayLike<unknown>, f?: (v: unknown, i: number) => unknown) => {
        if (Number(a?.length ?? 0) > 200_000) throw new KitError('a list of more than 200,000');
        return f ? Array.from(a, f) : Array.from(a);
      },
      isArray: Array.isArray,
    },
  ),
  Map: function (of?: Iterable<[unknown, unknown]>) {
    return new Map(of);
  },
  Set: function (of?: Iterable<unknown>) {
    return new Set(of);
  },
  Object: Object.freeze({
    keys: (o: object) => Object.keys(o),
    values: (o: object) => Object.values(o),
    entries: (o: object) => Object.entries(o),
  }),
  Number: Object.assign((v: unknown) => Number(v), { isFinite: Number.isFinite }),
  String: (v: unknown) => String(v),
  Boolean: (v: unknown) => Boolean(v),
  parseInt: (v: string, r?: number) => parseInt(v, r ?? 10),
  parseFloat: (v: string) => parseFloat(v),
  isNaN: (v: number) => Number.isNaN(Number(v)),
  isFinite: (v: number) => Number.isFinite(Number(v)),
  Infinity: Infinity,
  NaN: NaN,
  undefined: undefined,
};

const maths = Object.freeze({
  ...Object.fromEntries(Object.getOwnPropertyNames(Math).map((k) => [k, Math[k as 'PI']])),
  random: () => {
    throw new KitError('Math.random makes every frame different: use p.rand(seed)');
  },
});

/** One kit, ready to draw any frame. Each call of `fresh` starts from nothing, so that a frame never
 * depends on the ones drawn before it: they are drawn in any order, in several tabs. */
export function compiled(source: string, wanted: string[]) {
  const body = tamed(source);
  const globals = { Math: maths, ...plain };
  const names = Object.keys(globals);
  const make = new Function(
    'k$tick',
    'k$key',
    ...names.map((n) => `k_${n}`),
    `"use strict";${body}\n;return {${wanted.map((w) => `${JSON.stringify(w)}:typeof k_${w}==='function'?k_${w}:null`).join(',')}};`,
  );
  return {
    fresh(): Record<string, ((...args: unknown[]) => void) | null> {
      let steps = 0;
      const tick = () => {
        if (++steps > MOST_STEPS) throw new KitError('too much work for one frame: fewer loops');
      };
      const key = (k: unknown) => {
        if (typeof k === 'number') return k;
        const name = String(k);
        if (BARRED.test(name)) throw new KitError(`"${name}" can't be used`);
        return name;
      };
      return make(tick, key, ...names.map((n) => globals[n as 'Math']));
    },
  };
}
