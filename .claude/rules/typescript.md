# TypeScript rules

**Scope**: `*.ts` (primarily `gateway/`)

Things ESLint, Prettier, and `tsc --noEmit` cannot catch. The Gateway runs on Bun.

## Modules

- **ES module imports with `.js` extension**, even for `.ts` source files:
  `import { Sentry } from './src/infra/Sentry.js';`
- **Default export** for class files (one class per file, file name matches class).
  **Named exports** for data files (types, constants, fixtures).
- File name is PascalCase and equals the exported class name: `OiCommand.ts` →
  `class OiCommand`.

## Constants

- **No module-level `const FOO = ...`** in service, command, adapter, or handler
  files. Use `private static readonly` class attributes for constants that belong
  to the class.
- Lookup tables live in dedicated data files (`gateway/src/data/`), imported by
  the class that uses them.

## Types

- **No `any`** without an inline justification comment. Prefer `unknown` +
  narrowing, or define the shape.
- **No `as X`** casts without justification — prefer type guards and narrowing.

## Runtime

- Bun, not Node.js. Prefer Bun builtins (`Bun.file`, `Bun.env`) over `fs`/
  `process.env` when they exist.

## Design patterns: the language first

The same idea as the [Python rules](./python.md#design-patterns-the-language-first),
where TypeScript has the feature:

- **Functions and closures** over one-method classes (Strategy, Command); a
  `Record<Key, Handler>` over a factory class or a `switch` on a string.
- **Discriminated unions** with an exhaustive `switch` (`never` in the default branch)
  over Visitor or `instanceof` chains.
- **Generators and `for...of`** over hand-written iterators.
- **An instance built once at startup and passed in** over a static class holding state.
  Existing static classes (`Resenhazord2`, the event classes) change only when touched for
  another reason.
- **Composition over `extends`**; `extends` only where a library requires it.

## Size limits

See CLAUDE.md Code Philosophy for the canonical numbers (≤ 3 public methods / ≤ 7
attributes / ≤ 150 LOC per class, ≤ 4 params per function). Apply equally to TS.
