# react-modern-practices

Keeps React code on the patterns of the versions a project actually has installed, and lists everything an
upgrade to React 19, React Router 7-8, Vite 8 or TypeScript 6-7 will touch.

A Python scanner (standard library only) reads the installed versions from `node_modules`, falling back to
`package.json`, and checks the frontend's source and config against a set of rules. Each rule turns on when
its version is installed:

- **Before** the upgrade, a rule is backlog: the report lists the files that must change and the behaviour
  changes to test by hand.
- **After** the upgrade, it is a rule for new code: the skill has Claude fix every hit on lines it wrote.

So the same skill tells Claude to keep writing `forwardRef` on React 18, and to stop on React 19.

## What it checks

| Track | Examples |
|---|---|
| React 18 → 19 | global `JSX` namespace, `useRef()` with no argument, ref callbacks that return a value, `react-dom/test-utils`, string refs, legacy context, `propTypes` / `defaultProps`, Suspense and error-boundary behaviour changes, `@testing-library/react` below 16 |
| React Router 6 → 8 | `react-router-dom` imports and dependency, `json()` / `defer()` |
| Vite 7 → 8 | `manualChunks` object form, `rollupOptions`, esbuild options, `commonjsOptions`, plugin `load` hooks, default build target |
| TypeScript 5 → 7 | `baseUrl`, removed `module` / `moduleResolution` values, `types` default, `dom.iterable`, `module Foo {}`, import `assert`, tools that need the compiler API |
| Modernize | `forwardRef`, `<Ctx.Provider>`, `<Ctx.Consumer>`, `MutableRefObject`, class components, legacy lifecycles, `import React` for JSX, `.jsx` files |

## What the scanner cannot see

[upgrade-lessons.md](skills/react-modern-practices/references/upgrade-lessons.md) covers the behaviour changes that pass
lint, types, tests and the build and still break an app: the symptom, the cause, the fix and the test for each, plus
the order to release in and what to check before and after each release.

## Run it yourself

```bash
python3 plugins/react-modern-practices/skills/react-modern-practices/scripts/scan.py --root path/to/frontend
python3 .../scan.py --summary                      # counts per rule
python3 .../scan.py --active-only --files a.tsx b.tsx  # what applies now, in these files
python3 .../scan.py --json                         # for scripts and CI
```

Without `--root`, the scanner walks up from the working directory to the first `package.json` that depends on
`react`, then looks one level below the git root.

## Limits

Rules are regular expressions, not a parser: they find candidates, and a few need judgment (for example
`defaultProps` is fine on a class component). Behaviour rules point at places to test by hand; they do not
prove a regression.
