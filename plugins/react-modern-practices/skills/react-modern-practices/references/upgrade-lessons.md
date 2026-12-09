# What broke in real upgrades, and how to catch it

Read this when you plan, build, release or debug an upgrade to React 19, React Router 7-8, Vite 8 or Radix 1.8.
The scanner finds code that must change. These are the behaviour changes it cannot see: lint, types, unit tests
and the build all passed with every one of them present.

| Symptom | Cause | Section |
|---|---|---|
| "Maximum update depth exceeded", with no loop in the code | an effect sets state on every render | React 19 |
| The last answer or edit before a submit is lost | a ref written inside a state updater | React 19 |
| A click leaves the old page up, with no loader | router navigations run as transitions | React Router |
| A popover stays open after a click outside it | Radix waits for a `click` that never comes | Radix |
| First load is slower, though the bytes barely changed | the first page is split into hundreds of chunks | Vite 8 |
| `Module "path" has been externalized`, in some builds only | a Node built-in in a development-mode build | Vite 8 |

## React 19

**Update-depth limit.** React throws after about 50 commits in a row that each leave another update waiting.
React 19 also counts an ordinary `setState` in `useEffect`; React 18 did not. Fast typing, a held key or a player
that renders every frame reaches 50 with no loop in the code. Two patterns cause it:

```tsx
// 1. The dependency is a JSX element, which is new on every render.
useEffect(() => setHasFooter(Boolean(footer)), [footer]); // sets state after every render
const hasFooter = Boolean(footer);                        // fix: derive it. If an effect must stay,
                                                          // depend on Boolean(footer), not footer

// 2. Returning the old value from an updater can still schedule a render.
setSize((prev) => (isSame(prev, next) ? prev : next));
if (!isSame(sizeRef.current, next)) {                     // fix: compare before calling the setter
  sizeRef.current = next;
  setSize(next);
}
```

Test it by rendering past the limit with no idle time. Testing Library's `rerender` runs inside `act()`, which
flushes the waiting updates and hides the bug, so use a root of your own:

```tsx
const errors: unknown[] = [];
const root = createRoot(document.createElement('div'), { onUncaughtError: (e) => errors.push(e) });
for (let i = 0; i < 60; i += 1) flushSync(() => root.render(<Panel footer={<span>{i}</span>} />));
expect(errors).toEqual([]); // run it without the fix first: it must fail
```

If the component has its own error boundary, collect `onCaughtError` too.

**Refs written inside a state updater.** `setAnswers((prev) => { ref.current = next; return next; })` followed by
`submit()` in the same click can read the old ref, because the updater may run at the next render. Compute the
next value first, write the ref, then call `setAnswers(next)`.

**Parent flags set from `useEffect`.** They can trail the screen by a render, so a submit in that gap reads the old
flag. Use `useLayoutEffect` when the parent must know in the same commit.

**Error reporting.** Render errors caught by a boundary are no longer re-thrown. Add a test that an error inside
your innermost boundary reaches the error reporter exactly once.

**Types of libraries that still use the global `JSX` namespace.** With `skipLibCheck` they silently become `any`.
Declare the global namespace for them until they update.

## React Router 7-8

A declarative `<BrowserRouter>` wraps every navigation in `startTransition` from v7 on (on 6.x, the
`v7_startTransition` flag). A click to a lazy page then keeps the old screen, with no loader and live buttons,
until the chunk downloads: 4-5 s on mobile 4G in one app. Use `<BrowserRouter useTransitions={false}>` to show the
Suspense fallback at once. Test it with a lazy page whose import never resolves: the loader must appear.

Go 6 → 6.30 with the future flags → 7 → 8, one release each. v8 has no `react-router-dom`; move the imports to
`react-router` and update the bundler's chunk and pre-bundle lists too.

## Radix 1.8

Installing React 19 can make npm re-resolve Radix inside its existing range, so a Radix upgrade arrives unannounced.
Ship it first, on its own, on React 18.

From `@radix-ui/react-dismissable-layer` 1.2, an outside press closes a Popover or Dialog on the `click` that follows
it, not on `pointerdown`. The layer stays open when the pressed element is disabled (it never gets a `click`) or stops
propagation of any event of the press (`mousedown`, `pointerup`, `mouseup`, `click`). Search for `stopPropagation`, then
press outside by hand. The layer must close on the first press:

- on a card that stops propagation
- on a disabled button
- by touch
- on a Dialog, after a Select inside it was opened by mouse and closed with Escape

If many places stop propagation, patch `react-dismissable-layer` to close on `pointerdown` again, pin that exact version
with `overrides`, and pin the behaviour with a test. Changing every handler misses the next one.

## Vite 8 (Rolldown)

**Chunks on the first page.** Rolldown splits shared code by which lazy routes reach it. With only vendor groups, one
app with about 450 chunks went from 7 to 259 files on its first page and loaded about 20% slower on mobile 4G, with
almost the same bytes. Count the files `index.html` loads before and after. Put the first page back in one chunk:

```js
build: {
  rolldownOptions: {
    output: {
      codeSplitting: {
        groups: [
          // Whole scopes: an SDK split across packages otherwise leaks into the app chunk.
          { name: 'vendor-sentry', test: /node_modules[\\/]@sentry(-internal)?[\\/]/ },
          // Everything else the first page imports. Leave its priority unset: at -1 it swallowed vendor chunks.
          { name: 'app-initial', tags: ['$initial'] },
        ],
      },
    },
  },
}
```

Add a build plugin that fails the build when a vendor chunk disappears, a lazy vendor loads with the first page, or
the first page passes a set number of files. Nothing else notices.

**Node built-ins in browser code.** A dependency that calls `require('path')` gets a stub. In a production build the
stub is an empty object. In a build with `NODE_ENV=development` (preview and staging builds often are), reading a
property from it throws on Vite 8, where a CommonJS `require('path').extname` did not on Vite 7. Production and
its tests pass while every page that imports the package crashes on previews. Build in each mode you deploy, search the
output for `has been externalized for browser compatibility`, and replace the package with a browser-safe one or alias
the built-in to a browser version. A healthy production build does not prove the package works there: calling
a function from the empty stub still fails.

**Defaults that moved.** `build.target` rose (pin the old list to keep those browsers). CSS is minified by
lightningcss, which can revive rules that an invalid selector in the same list used to void, such as `:global(...)`
in plain SCSS; `cssMinify: 'esbuild'` keeps the old output until they are fixed.

**Tests.** Vite 8's module runner itself calls `.at()`. A polyfill test that deletes a built-in and re-imports the
module breaks the runner; export an install function and call that instead.

## Clean-ups after the upgrade

- Do them last: `ref` as a prop and `<Ctx value>` do not work on React 18, so they remove the rollback.
- One pattern per PR, by codemod, with the lint rule that rejects the pattern in the same PR.
- Turn `react/jsx-uses-react` off, or lint never reports an unused `import React`.
- `main` keeps adding the old pattern while the PR waits: run lint again after every rebase.
- `Tooltip.Provider` and `Toast.Provider` are Radix components, not contexts, and error boundaries stay classes.
  The scanner lists some of both: leave them.

## Releasing

Order: source fixes that also run on the old versions, Radix, React, Router one major at a time, test tooling, Vite,
clean-ups. Put each runtime upgrade in its own production release, so a new error has one suspect.

Before merging a bundler upgrade:

1. Build in every mode you deploy (production, e2e, preview), with that environment's flags.
2. Load **every** built chunk in a real browser. Page tests only reach the chunks they visit. Serve the build, open a
   page of it with Playwright and API calls blocked, and collect the failures:

   ```js
   const chunks = fs.readdirSync('dist/assets').filter((f) => f.endsWith('.js'));
   const failed = await page.evaluate(async (files) => {
     const out = [];
     for (const f of files) await import(`/assets/${f}`).catch((e) => out.push(`${f}: ${e}`));
     return out;
   }, chunks);
   ```

3. Compare the first page with the old build on throttled mobile: files, bytes and time to a usable form.

After each release:

1. List new issues and errors **for that release** in the error tracker, about 30 minutes and then an hour after it.
   Compare with the previous release, since most errors are old. Look at preview and staging too.
2. Request the live assets and check the content type. A single-page-app fallback answers a missing file with HTML
   and a 200.
3. Walk the main signed-in flow by hand.
