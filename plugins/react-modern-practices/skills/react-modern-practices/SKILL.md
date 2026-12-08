---
name: react-modern-practices
description: Use when writing, reviewing or upgrading React, React Router, Vite or TypeScript code in a frontend, before finishing a frontend change, when planning a React 19 / React Router 7-8 / Vite 8 / TypeScript 6-7 upgrade, or when asked which code still uses old React patterns (forwardRef, Context.Provider, propTypes, defaultProps, class components, react-router-dom), or when an app misbehaves after such an upgrade (Maximum update depth exceeded, no loader on navigation, slower first load, "externalized for browser compatibility").
---

# React modern practices

Code must use the patterns of the versions **installed in the project**, not the newest ones you know and not
the old ones you are used to. The scanner decides which: every rule turns on when its version is installed.

## Before you finish a frontend change

1. Run the scanner on the files you changed (from the repo root; `--root` is the folder whose `package.json`
   depends on `react`, and can be left out when the scanner can find it):

   ```bash
   python3 <this skill's directory>/scripts/scan.py --root <frontend dir> --active-only \
     --files $(git diff --name-only origin/HEAD... -- '*.js' '*.jsx' '*.ts' '*.tsx' '*.mjs')
   ```

2. Fix every hit **on a line you added or changed**. Hits on untouched lines are the existing backlog: leave
   them unless the task is that cleanup.
3. Rules the scanner reports as inactive (`applies on react>=19`, ...) are the upgrade backlog. Do not apply
   them early: `ref` as a prop does nothing on React 18, and `<Ctx value>` renders nothing there.

## Planning an upgrade

Run it without `--active-only` and without `--files`: the report lists, per upgrade, every file that has to
change and every behaviour change to test by hand (`severity: behavior`). `--json` gives the same data for
scripts. `--exclude 'src/legacy/**'` skips paths.

The scanner cannot see runtime and bundler behaviour. **Read [references/upgrade-lessons.md](references/upgrade-lessons.md)
before you plan, release or debug an upgrade**: it lists what passed lint, types, tests and the build and still broke
(update-depth errors, frozen navigations, popovers that stay open, a first page split into hundreds of files,
preview-only crashes), with the fix and the test for each.

## Quick reference

| Rule | Turns on at | Write instead |
|---|---|---|
| M-FORWARDREF | react 19 | `ref` as a prop |
| M-CONTEXT-PROVIDER | react 19 | `<Ctx value={v}>` |
| M-MUTABLE-REF-OBJECT | react 19 | `RefObject<T>` |
| M-USEFORMSTATE | react 19 | `useActionState` from `react` |
| R19-USEREF-NOARG | react 19 | `useRef<T>(null)` |
| R19-GLOBAL-JSX | react 19 | `React.JSX.Element` |
| R19-REF-CALLBACK-RETURN | react 19 | `ref={(el) => { node.current = el; }}` |
| R19-TEST-UTILS | react 19 | `import { act } from 'react'` |
| R19-PROPTYPES / R19-DEFAULTPROPS | react 19 | TypeScript props, defaults in destructuring |
| RR8-DOM-PACKAGE | react-router 8 | import from `react-router` (`react-router/dom` for DOM-only APIs) |
| V8-ROLLUP-OPTIONS / V8-MANUALCHUNKS-OBJECT | vite 8 | `rolldownOptions`, `codeSplitting` |
| M-CLASS-COMPONENT, M-UNSAFE-LIFECYCLE | now | function component with hooks (error boundaries stay classes) |
| M-CONTEXT-CONSUMER | now | `useContext(Ctx)` |
| M-REACT-DEFAULT-IMPORT | now | named imports only |

`severity: behavior` rules (Suspense boundaries, error boundaries, plugin `load` hooks) are not code to rewrite:
they mark places to test by hand once that upgrade is installed.

## Example: a component that takes a ref, on React 19

```tsx
// React 18 (correct while react 18 is installed)
const SearchInput = forwardRef<HTMLInputElement, Props>((props, ref) => <input ref={ref} {...props} />);

// React 19: ref is an ordinary prop, so forwardRef goes
function SearchInput({ ref, ...props }: Props & { ref?: React.Ref<HTMLInputElement> }) {
  return <input ref={ref} {...props} />;
}
```
