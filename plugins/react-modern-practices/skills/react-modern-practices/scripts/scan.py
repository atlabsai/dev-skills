#!/usr/bin/env python3
"""List code that blocks a React / React Router / Vite / TypeScript upgrade, or uses a superseded pattern.

Every rule says when it applies: `now` (wrong at the installed versions) or `<pkg>>=<major>` (applies once
that major is installed, so before then it is upgrade backlog). Installed versions come from
`node_modules/<pkg>/package.json`, falling back to the range declared in `package.json`.

Usage:
  python3 scan.py [--root DIR] [--files F ...] [--exclude GLOB ...] [--active-only] [--summary | --json]

`--root` is the frontend directory (the one whose package.json depends on react). Without it, the scanner
walks up from the working directory, then looks one level below the git root.
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

CODE_EXT = (".js", ".jsx", ".ts", ".tsx", ".mjs")
CONFIG_EXT = (".js", ".mjs", ".cjs", ".ts", ".mts")
SKIP_DIRS = {"node_modules", "build", "dist", ".vite", "coverage", "storybook-static"}
VITE_CONFIGS = (
    "VITE_CONFIGS"  # placeholder root: every vite.config.* / vitest.config.* file
)
TRACKED = ("react", "react-router-dom", "react-router", "vite", "typescript")


@dataclass
class Rule:
    id: str
    track: str  # react19 | router8 | vite8 | ts7 | modernize
    applies: str  # "now" or "<pkg>>=<major>"
    severity: str  # breaks | behavior | deprecated | style
    title: str
    fix: str
    pattern: str | None = None
    exts: tuple[str, ...] = CODE_EXT
    roots: tuple[str, ...] = ("src",)
    hits: list[tuple[str, int, str]] = field(default_factory=list)


RULES: list[Rule] = [
    # React 19: build and type breaks
    Rule(
        "R19-GLOBAL-JSX",
        "react19",
        "react>=19",
        "breaks",
        "Global `JSX` namespace removed from @types/react 19",
        "Use `React.JSX.Element` (or `import type { JSX } from 'react'`).",
        r"(?<![.\w])JSX\.(Element|IntrinsicElements|ElementType)\b",
        (".ts", ".tsx"),
    ),
    Rule(
        "R19-USEREF-NOARG",
        "react19",
        "react>=19",
        "breaks",
        "`useRef()` with no argument is a type error in React 19",
        "Pass the initial value: `useRef<T>(null)` or `useRef<T | undefined>(undefined)`.",
        r"\buseRef(<[^>()]*>)?\(\s*\)",
    ),
    Rule(
        "R19-REF-CALLBACK-RETURN",
        "react19",
        "react>=19",
        "breaks",
        "Ref callback returns a value (React 19 reads a returned function as cleanup; TS rejects others)",
        "Wrap the body in braces: `ref={(el) => { node.current = el; }}`.",
        r"ref=\{\(?\s*\w+\s*\)?\s*=>\s*(?!\{)",
        (".jsx", ".tsx"),
    ),
    Rule(
        "R19-TEST-UTILS",
        "react19",
        "react>=19",
        "breaks",
        "`react-dom/test-utils` removed",
        "`import { act } from 'react'`.",
        r"react-dom/test-utils",
    ),
    Rule(
        "R19-STRING-REF",
        "react19",
        "react>=19",
        "breaks",
        "String refs removed",
        "Use `useRef` or a ref callback.",
        r"(?<![\w-])ref=\"[A-Za-z]",
        (".jsx", ".tsx"),
    ),
    Rule(
        "R19-LEGACY-ROOT",
        "react19",
        "react>=19",
        "breaks",
        "`ReactDOM.render` / `hydrate` / `unmountComponentAtNode` / `findDOMNode` removed",
        "Use `createRoot` / `hydrateRoot` from `react-dom/client`, and refs instead of `findDOMNode`.",
        r"\b(ReactDOM\.(render|hydrate|unmountComponentAtNode)\(|findDOMNode\b)",
    ),
    Rule(
        "R19-LEGACY-CONTEXT",
        "react19",
        "react>=19",
        "breaks",
        "Legacy context (`contextTypes` / `childContextTypes` / `getChildContext`) removed",
        "Use `createContext`.",
        r"\b(childContextTypes|contextTypes|getChildContext)\b",
    ),
    Rule(
        "R19-ELEMENT-REF",
        "react19",
        "react>=19",
        "breaks",
        "`element.ref` access removed (ref is a regular prop now)",
        "Read `element.props.ref`.",
        r"\b(children|child|element)\.ref\b",
    ),
    Rule(
        "R19-TEST-RENDERER",
        "react19",
        "react>=19",
        "breaks",
        "`react-test-renderer` and the shallow renderer are deprecated",
        "Use Testing Library.",
        r"react-test-renderer",
    ),
    # React 19: runtime behavior
    Rule(
        "R19-PROPTYPES",
        "react19",
        "react>=19",
        "behavior",
        "`propTypes` are silently ignored in React 19",
        "Delete them and type the props with TypeScript.",
        r"\.propTypes\s*=",
    ),
    Rule(
        "R19-DEFAULTPROPS",
        "react19",
        "react>=19",
        "behavior",
        "`defaultProps` is ignored on function components in React 19 (classes keep it)",
        "Use default values in the destructured props.",
        r"\.defaultProps\s*=",
    ),
    Rule(
        "R19-SUSPENSE",
        "react19",
        "react>=19",
        "behavior",
        "Suspense boundary: React 19 shows fallbacks sooner and no longer pre-renders siblings",
        "Test this boundary's loading sequence by hand after the upgrade.",
        r"<Suspense\b",
        (".jsx", ".tsx"),
    ),
    Rule(
        "R19-ERROR-BOUNDARY",
        "react19",
        "react>=19",
        "behavior",
        "Error boundary: React 19 no longer re-throws render errors",
        "Check error reporting still fires (`onCaughtError` / `onUncaughtError` on `createRoot`).",
        r"\b(componentDidCatch|getDerivedStateFromError)\b",
    ),
    # React Router 7 / 8
    Rule(
        "RR8-DOM-PACKAGE",
        "router8",
        "react-router>=8",
        "breaks",
        "`react-router-dom` package removed in v8",
        "Import from `react-router` (DOM-only APIs like `RouterProvider` from `react-router/dom`). "
        "Codemod: `npx react-router-codemod v8-migration`.",
        r"""['"]react-router-dom['"]""",
        CODE_EXT,
        ("src", VITE_CONFIGS),
    ),
    Rule(
        "RR7-JSON-DEFER",
        "router8",
        "react-router>=7",
        "breaks",
        "`json()` / `defer()` removed in v7",
        "Return plain objects or promises from loaders, or use `data()`.",
        r"import\s*\{[^}]*\b(json|defer)\b[^}]*\}\s*from\s*['\"]react-router(-dom)?['\"]",
    ),
    # Vite 8
    Rule(
        "V8-MANUALCHUNKS-OBJECT",
        "vite8",
        "vite>=8",
        "breaks",
        "`build.rollupOptions.output.manualChunks` object form removed",
        "Rewrite as Rolldown `codeSplitting` groups (the function form still works but is deprecated).",
        r"manualChunks\s*:\s*\{",
        CONFIG_EXT,
        (VITE_CONFIGS,),
    ),
    Rule(
        "V8-ROLLUP-OPTIONS",
        "vite8",
        "vite>=8",
        "deprecated",
        "`build.rollupOptions` / `worker.rollupOptions` renamed",
        "Rename to `rolldownOptions`.",
        r"\brollupOptions\b",
        CONFIG_EXT,
        (VITE_CONFIGS,),
    ),
    Rule(
        "V8-ESBUILD-OPTIONS",
        "vite8",
        "vite>=8",
        "deprecated",
        "`esbuild` / `optimizeDeps.esbuildOptions` / `transformWithEsbuild` replaced by Oxc and Rolldown",
        "Use `oxc` / `optimizeDeps.rolldownOptions` / `transformWithOxc`.",
        r"\b(esbuildOptions|transformWithEsbuild)\b|^\s*esbuild\s*:",
        CONFIG_EXT,
        (VITE_CONFIGS, "scripts"),
    ),
    Rule(
        "V8-COMMONJS-OPTIONS",
        "vite8",
        "vite>=8",
        "breaks",
        "`build.commonjsOptions` is a no-op in Vite 8",
        "Remove it and check CommonJS default imports (`legacy.inconsistentCjsInterop` is a stopgap).",
        r"\bcommonjsOptions\b",
        CONFIG_EXT,
        (VITE_CONFIGS,),
    ),
    Rule(
        "V8-PLUGIN-LOAD",
        "vite8",
        "vite>=8",
        "behavior",
        "Plugin `load`/`transform` hook: Rolldown detects module type by extension",
        "Return `{ code, moduleType: 'js' }` when the id has no .js extension.",
        r"^\s*(load|transform)\s*\(",
        CONFIG_EXT,
        (VITE_CONFIGS, "scripts"),
    ),
    Rule(
        "V8-HOT-ACCEPT-URL",
        "vite8",
        "vite>=8",
        "breaks",
        "`import.meta.hot.accept` with a URL removed",
        "Pass a module id.",
        r"import\.meta\.hot\.accept\(\s*['\"]",
    ),
    # TypeScript 7 (source)
    Rule(
        "TS7-NAMESPACE-MODULE-KEYWORD",
        "ts7",
        "typescript>=7",
        "breaks",
        "`module Foo {}` namespace syntax removed",
        "Use `namespace Foo {}` (ambient `declare module 'x'` is unaffected).",
        r"^\s*(export\s+)?(declare\s+)?module\s+[A-Za-z_][\w.]*\s*\{",
        (".ts", ".tsx"),
    ),
    Rule(
        "TS7-IMPORT-ASSERTS",
        "ts7",
        "typescript>=7",
        "breaks",
        "Import `assert { type }` removed",
        "Use `with { type: 'json' }`.",
        r"\bassert\s*\{\s*type\s*:",
    ),
    # Modernize: the current coding style
    Rule(
        "M-FORWARDREF",
        "modernize",
        "react>=19",
        "style",
        "`forwardRef` is unnecessary in React 19 (ref is a normal prop)",
        "Take `ref` as a prop: `function Input({ ref, ...props }: Props & { ref?: React.Ref<HTMLInputElement> })`.",
        r"\bforwardRef\b",
    ),
    Rule(
        "M-CONTEXT-PROVIDER",
        "modernize",
        "react>=19",
        "style",
        "`<Ctx.Provider>` is superseded by rendering `<Ctx>` directly in React 19",
        "`<ThemeContext value={v}>…</ThemeContext>`.",
        r"<\w+\.Provider\b",
        (".jsx", ".tsx"),
    ),
    Rule(
        "M-CONTEXT-CONSUMER",
        "modernize",
        "now",
        "style",
        "`<Ctx.Consumer>` render prop",
        "Use `useContext(Ctx)` (or `use(Ctx)` on React 19).",
        r"<\w+\.Consumer\b",
        (".jsx", ".tsx"),
    ),
    Rule(
        "M-MUTABLE-REF-OBJECT",
        "modernize",
        "react>=19",
        "style",
        "`MutableRefObject` is deprecated in React 19 types (`useRef` returns a mutable `RefObject`)",
        "Use `RefObject<T>`.",
        r"\bMutableRefObject\b",
        (".ts", ".tsx"),
    ),
    Rule(
        "M-USEFORMSTATE",
        "modernize",
        "react>=19",
        "style",
        "React's `useFormState` was renamed",
        "Use `useActionState` from `react`.",
        r"import\s*\{[^}]*\buseFormState\b[^}]*\}\s*from\s*['\"]react(-dom)?['\"]",
    ),
    Rule(
        "M-UNSAFE-LIFECYCLE",
        "modernize",
        "now",
        "style",
        "Legacy class lifecycles",
        "Rewrite as a function component with hooks.",
        r"\b(UNSAFE_)?component(WillMount|WillReceiveProps|WillUpdate)\b",
    ),
    Rule(
        "M-CLASS-COMPONENT",
        "modernize",
        "now",
        "style",
        "Class component (only error boundaries still need a class)",
        "Rewrite as a function component unless it is an error boundary.",
        r"class\s+\w+\s+extends\s+(React\.)?(Pure)?Component\b",
    ),
    Rule(
        "M-REACT-DEFAULT-IMPORT",
        "modernize",
        "now",
        "style",
        "`import React from 'react'` only for JSX (unneeded with the automatic JSX runtime)",
        "Import the named hooks and types you use; drop the default import if `React.` is unused.",
        r"^import\s+React\s*(,\s*\{[^}]*\})?\s+from\s+['\"]react['\"]",
    ),
    Rule(
        "M-JSX-FILE",
        "modernize",
        "now",
        "style",
        "Untyped .jsx file",
        "Convert to .tsx when you next change it substantially.",
        None,
        (".jsx",),
    ),
]

TRACK_NAMES = {
    "react19": "React 18 → 19",
    "router8": "React Router 6 → 8",
    "vite8": "Vite 7 → 8",
    "ts7": "TypeScript 5 → 7",
    "modernize": "Modernize (current coding style)",
}


class Scanner:
    def __init__(self, root: Path, excludes: list[str]):
        self.root = root
        self.excludes = excludes
        self.pkg = json.loads((root / "package.json").read_text())

    def installed(self, name: str) -> str | None:
        try:
            return json.loads(
                (self.root / "node_modules" / name / "package.json").read_text()
            )["version"]
        except (OSError, ValueError, KeyError):
            declared = {
                **self.pkg.get("dependencies", {}),
                **self.pkg.get("devDependencies", {}),
            }.get(name)
            match = re.search(r"\d+(\.\d+)*", declared or "")
            return match.group() if match else None

    def major(self, name: str) -> int:
        version = self.installed(name)
        return int(version.split(".")[0]) if version else 0

    def is_active(self, applies: str) -> bool:
        if applies == "now":
            return True
        name, version = applies.split(">=")
        return self.major(name) >= int(version)

    def rel(self, path: Path) -> str:
        try:
            return path.resolve().relative_to(self.root).as_posix()
        except ValueError:
            return path.as_posix()

    def excluded(self, path: Path) -> bool:
        rel = self.rel(path)
        return any(fnmatch.fnmatch(rel, pattern) for pattern in self.excludes)

    def vite_configs(self) -> list[Path]:
        return sorted(
            p
            for prefix in ("vite.config.", "vitest.config.")
            for p in self.root.glob(prefix + "*")
            if p.suffix in CONFIG_EXT
        )

    def walk(self, root_name: str, exts: tuple[str, ...]):
        if root_name == VITE_CONFIGS:
            yield from (p for p in self.vite_configs() if p.suffix in exts)
            return
        base = self.root / root_name
        if not base.is_dir():
            return
        for dirpath, dirs, files in os.walk(base):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
            for name in files:
                if name.endswith(exts):
                    yield Path(dirpath) / name

    def scan(self, only_files: list[Path] | None) -> None:
        for rule in RULES:
            regex = re.compile(rule.pattern, re.MULTILINE) if rule.pattern else None
            targets = only_files or [
                p for r in rule.roots for p in self.walk(r, rule.exts)
            ]
            for path in targets:
                if path.suffix not in rule.exts or self.excluded(path):
                    continue
                if regex is None:
                    rule.hits.append((self.rel(path), 0, ""))
                    continue
                try:
                    text = path.read_text(errors="ignore")
                except OSError:
                    continue
                lines = text.splitlines()
                for match in regex.finditer(text):
                    line = text.count("\n", 0, match.start()) + 1
                    rule.hits.append(
                        (self.rel(path), line, lines[line - 1].strip()[:120])
                    )

    def config_checks(self) -> list[dict]:
        out: list[dict] = []

        def add(rule_id: str, track: str, path: str, title: str, fix: str) -> None:
            out.append(
                {
                    "id": rule_id,
                    "track": track,
                    "file": path,
                    "title": title,
                    "fix": fix,
                }
            )

        for tsconfig in sorted(self.root.glob("tsconfig*.json")):
            raw = tsconfig.read_text()
            rel = self.rel(tsconfig)
            checks = [
                (
                    r'"baseUrl"',
                    "TS7-BASEURL",
                    "`baseUrl` removed in TS 7",
                    "Drop it; prefix `paths` with `./src/`.",
                ),
                (
                    r'"target"\s*:\s*"es5"',
                    "TS7-TARGET-ES5",
                    "`target: es5` removed",
                    "Use ES2020 or later.",
                ),
                (
                    r'"moduleResolution"\s*:\s*"(node|node10|classic)"',
                    "TS7-MODULE-RESOLUTION",
                    "`moduleResolution` node/node10/classic removed",
                    "Use `bundler`.",
                ),
                (
                    r'"module"\s*:\s*"(amd|umd|system|systemjs|none)"',
                    "TS7-MODULE",
                    "`module` amd/umd/system/none removed",
                    "Use `esnext`.",
                ),
                (
                    r'"(esModuleInterop|allowSyntheticDefaultImports|alwaysStrict)"\s*:\s*false',
                    "TS7-INTEROP-FALSE",
                    "esModuleInterop / allowSyntheticDefaultImports / alwaysStrict can no longer be false",
                    "Remove the `false`.",
                ),
                (
                    r'"(downlevelIteration|outFile)"',
                    "TS7-REMOVED-OPTION",
                    "`downlevelIteration` / `outFile` removed",
                    "Delete the option.",
                ),
                (
                    r'"dom\.iterable"',
                    "TS7-DOM-ITERABLE",
                    "`dom.iterable` is empty since TS 6 (merged into `dom`)",
                    "Remove it from `lib`.",
                ),
            ]
            for pattern, rule_id, title, fix in checks:
                if re.search(pattern, raw, re.IGNORECASE):
                    add(rule_id, "ts7", rel, title, fix)
            standalone = '"compilerOptions"' in raw and '"extends"' not in raw
            if standalone and '"types"' not in raw:
                add(
                    "TS7-TYPES-DEFAULT",
                    "ts7",
                    rel,
                    "No `types` set: since TS 6 `types` defaults to [], so @types/* stop loading automatically",
                    'Add an explicit list (e.g. `"types": ["node", "vite/client"]`) or `["*"]`.',
                )
            if standalone and '"strict"' not in raw:
                add(
                    "TS7-STRICT-DEFAULT",
                    "ts7",
                    rel,
                    "`strict` defaults to true since TS 6",
                    "Set `strict` explicitly.",
                )

        deps = {
            **self.pkg.get("dependencies", {}),
            **self.pkg.get("devDependencies", {}),
        }
        testing_library = self.major("@testing-library/react")
        if 0 < testing_library < 16:
            add(
                "R19-TESTING-LIBRARY",
                "react19",
                "package.json",
                f"@testing-library/react {self.installed('@testing-library/react')} does not support React 19",
                "Upgrade to 16.x and add `@testing-library/dom`.",
            )
        api_users = [
            d
            for d in (
                "typescript-eslint",
                "@typescript-eslint/parser",
                "@storybook/react-vite",
                "react-docgen-typescript",
                "vite-plugin-checker",
                "ts-node",
            )
            if d in deps
        ]
        if api_users:
            add(
                "TS7-NO-COMPILER-API",
                "ts7",
                "package.json",
                "TS 7.0 ships no compiler API; these tools need the TS 6 API: "
                + ", ".join(api_users),
                "Alias `typescript` to `@typescript/typescript6` and install TS 7 as `@typescript/native`, "
                "or wait for 7.1.",
            )
        if "react-router-dom" in deps:
            add(
                "RR8-DEPENDENCY",
                "router8",
                "package.json",
                "`react-router-dom` dependency (removed in v8)",
                "Replace it with `react-router`.",
            )
        configs = self.vite_configs()
        has_target = any(re.search(r"\btarget\s*:", p.read_text()) for p in configs)
        if configs and not has_target and "browserslist" not in self.pkg:
            add(
                "V8-DEFAULT-TARGET",
                "vite8",
                self.rel(configs[0]),
                "No `build.target`: Vite 8 raises the default to Chrome/Edge 111, Firefox 114, Safari 16.4",
                "Accept it (drops Safari 16.0–16.3) or pin `build.target`.",
            )
        return out


def depends_on_react(directory: Path) -> bool:
    try:
        pkg = json.loads((directory / "package.json").read_text())
    except (OSError, ValueError):
        return False
    return "react" in {**pkg.get("dependencies", {}), **pkg.get("devDependencies", {})}


def find_root(start: Path) -> Path | None:
    for directory in (start, *start.parents):
        if depends_on_react(directory):
            return directory
    try:
        top = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            cwd=start,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None
    candidates = [
        p for p in sorted(Path(top).iterdir()) if p.is_dir() and depends_on_react(p)
    ]
    return candidates[0] if len(candidates) == 1 else None


def print_markdown(
    scanner: Scanner, rules: list[Rule], configs: list[dict], summary: bool
) -> None:
    installed = ", ".join(f"{n} {v}" for n in TRACKED if (v := scanner.installed(n)))
    print("# React / Router / Vite / TS upgrade and modernization scan\n")
    print(f"Root: `{scanner.root}`  \nInstalled: {installed}\n")
    print(
        "| Track | Rule | When | Severity | Files | Hits |\n|---|---|---|---|---|---|"
    )
    for r in rules:
        if r.hits:
            when = "now" if scanner.is_active(r.applies) else f"on {r.applies}"
            files = len({h[0] for h in r.hits})
            print(
                f"| {TRACK_NAMES[r.track]} | {r.id} | {when} | {r.severity} | {files} | {len(r.hits)} |"
            )
    for c in configs:
        print(f"| {TRACK_NAMES[c['track']]} | {c['id']} | config | breaks | 1 | 1 |")
    if summary:
        return
    for track, name in TRACK_NAMES.items():
        track_rules = [r for r in rules if r.track == track and r.hits]
        track_configs = [c for c in configs if c["track"] == track]
        if not track_rules and not track_configs:
            continue
        print(f"\n## {name}\n")
        for c in track_configs:
            print(f"### {c['id']}: {c['title']}\nFix: {c['fix']}\n- `{c['file']}`\n")
        for r in track_rules:
            when = (
                "applies now"
                if scanner.is_active(r.applies)
                else f"applies on {r.applies}"
            )
            print(f"### {r.id}: {r.title} ({r.severity}, {when})\nFix: {r.fix}\n")
            by_file: dict[str, list[int]] = {}
            for path, line, _ in r.hits:
                by_file.setdefault(path, []).append(line)
            for path in sorted(by_file):
                lines = ", ".join(str(n) for n in by_file[path] if n)
                print(f"- `{path}`" + (f" (lines {lines})" if lines else ""))
            print()


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--root", help="Frontend directory (its package.json depends on react)"
    )
    parser.add_argument("--files", nargs="*", help="Only scan these files")
    parser.add_argument(
        "--exclude",
        nargs="*",
        default=[],
        help="Glob patterns, relative to --root, to skip",
    )
    parser.add_argument(
        "--active-only",
        action="store_true",
        help="Only rules that apply at the installed versions",
    )
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--summary", action="store_true", help="Counts only")
    output.add_argument("--json", action="store_true")
    args = parser.parse_args()

    cwd = Path.cwd()
    root = Path(args.root).resolve() if args.root else find_root(cwd)
    if root is None or not depends_on_react(root):
        print(
            "No frontend found: pass --root <dir whose package.json depends on react>.",
            file=sys.stderr,
        )
        return 2

    def resolve(name: str) -> Path:
        path = Path(name)
        if path.is_absolute():
            return path
        return (
            (cwd / path).resolve() if (cwd / path).exists() else (root / path).resolve()
        )

    only = [resolve(f) for f in args.files] if args.files else None
    scanner = Scanner(root, args.exclude)
    scanner.scan(only)
    configs = [] if only else scanner.config_checks()
    rules = [r for r in RULES if scanner.is_active(r.applies) or not args.active_only]

    if args.json:
        report = {
            "root": str(root),
            "installed": {n: scanner.installed(n) for n in TRACKED},
            "rules": [
                {
                    "id": r.id,
                    "track": r.track,
                    "applies": r.applies,
                    "active": scanner.is_active(r.applies),
                    "severity": r.severity,
                    "title": r.title,
                    "fix": r.fix,
                    "hits": [{"file": f, "line": n, "code": c} for f, n, c in r.hits],
                }
                for r in rules
            ],
            "config": configs,
        }
        print(json.dumps(report, indent=1))
        return 0
    print_markdown(scanner, rules, configs, args.summary)
    return 0


if __name__ == "__main__":
    sys.exit(main())
