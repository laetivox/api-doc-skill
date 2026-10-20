---
name: java-api-doc
description: This skill should be used when generating or updating customer-facing API documentation for Spring Boot / Spring MVC projects from source Javadoc, or when auditing and repairing Javadoc completeness before publishing an API doc. It defines the @apiScope / @apiName / @apiDesc Javadoc contract, lints controllers and DTOs, and emits a standardized Markdown API document with request/response field tables, JSON examples, optional push payload structures, error codes and a quick-reference index.
---

# Java API Doc Generator

## Purpose

Turn Java source (Spring MVC controllers + DTOs) into a customer-facing Markdown API document, with a lint gate that guarantees every documented field and parameter has a Javadoc source. Never invent business rules: Javadoc and code are the only facts.

The two scripts are project-agnostic. Every project difference (source layout, controller package, response envelope, auth header, push topics, error-code source, sample values) lives in `api-doc.config.json`, never in the scripts.

## When to Use

Use when asked to:

- Produce or refresh an interface/API document (通用接口文档, 开放接口文档, 客户接口文档) for a Spring Boot / Spring MVC project.
- Add or repair Javadoc for controllers, inputs, outputs, or push payloads.
- Audit whether Javadoc coverage is complete before releasing a document.
- Generate client-facing field tables and examples from code.

Do not use for OpenAPI/Swagger annotation generation, or for non-Spring projects without adapting the parser.

## Workflow

### 1. Adapt the configuration (do this before anything else)

Copy `scripts/*.py` into the target repository (e.g. `scripts/`) and put a filled `api-doc.config.json` at the repo root (template: `assets/api-doc.config.json`).

| Key | Meaning | Typical value |
|---|---|---|
| `src` / `srcRoots` | Java source roots. `srcRoots` wins; if `src` is missing, `*/src/main/java` is scanned (multi-module) | `"src/main/java"` / `["a/src/main/java"]` |
| `controllerIncludes` | Path keywords used **only** to catch controllers with no `@RestController`/`@Controller` annotation | `["controller", "web"]` |
| `scope` / `scopes` | Which `@apiScope` value this document collects; `scopes` is the legal value set | `"common"` / `["common","customer"]` |
| `title` / `intro` / `version` / `output` | Document identity and output path (`version` empty → git tag) | 见模板 |
| `apiPrefix` / `controllerOrder` | Common path prefix (prose only) and controller ordering | `"/open-api"` |
| `responseType` / `pageType` | Response envelope and page wrapper class names; empty → auto-detected from source | `"ApiResponse"` / `"PageResult"` |
| `pageListField` / `pageParams` / `pageStart` / `defaultVerb` | Page list field name, pagination parameter names, first page index, verb for method-level `@RequestMapping` without `method =` | `dataList`, `pageNum`, `showNum`, `GET` |
| `auth.header` / `intro` / `valueHint` / `note` | Auth header name, prose, placeholder shown in samples | `Authorization` |
| `extraTypes` | Outward-facing types not referenced by any controller signature (push payloads) | `["OrderPushPayload"]` |
| `pushTopics` | Push topics as `[code, 名称, 说明, payload类名]`; empty → "不涉及消息推送" | 见模板 |
| `pushTypeField` | Field carrying the topic name inside the payload | `typeName` |
| `specialSamples` / `nameSamples` | Pin sample values by field name / lower-case field name | `{"callbackUrl": "https://..."}` |
| `sampleYear` / `envelopeSamples` | Year used in date samples; override envelope sample fields | `2026`, `{"message":"success"}` |
| `errorCodeFiles` / `errorCodePattern` / `errorCodePrefixes` / `errorCodeNote` | Where error codes come from and which ranges to publish | 见模板 |
| `scopeDesc` / `boundaryNotes` | Scope sentence and extra "out of scope" bullets | 见模板 |
| `internalMarkers` / `internalRemarkTags` | Blacklist regex for internal identifiers; comment prefixes to strip from customer text | 见模板 |
| `moduleLabelStrip` | Regex stripped from the front of controller class comments when building module labels | `^v\\d+\\s*` |

Minimum you must fill for a new project: `title`, `src`/`srcRoots`, `scope`, `responseType`, `pageType`, `auth`.

### 2. Inventory and repair Javadoc

Run the linter first, then fix every error before writing any prose:

```bash
python scripts/javadoc_lint.py            # Windows 用 python；macOS/Linux 用 python3
python scripts/javadoc_lint.py --root . --config api-doc.config.json --scope common
```

The linter walks each in-scope controller (recognized by `@RestController` / `@Controller`, not by package name), follows its request/response types recursively (fields only), and reports:

- missing class Javadoc on controllers and DTOs;
- missing method Javadoc, missing `@apiName`;
- `@apiScope` missing / duplicated / value not in `scopes`;
- `@param` names not matching the signature exactly (missing or extra);
- missing `@return` on non-void methods;
- DTO fields without Javadoc above the declaration, or documented with trailing `//`.

Supported route annotations: `@GetMapping/@PostMapping/@PutMapping/@DeleteMapping/@PatchMapping` and method-level `@RequestMapping` (verb from `method = RequestMethod.X`, otherwise `defaultVerb`).

Repair rules are in `references/javadoc-conventions.md`. Keep edits to comments only — never change annotations, signatures, field names or logic, and never invent enum values, ranges or error codes.

### 3. Lint until clean

Re-run until the report shows `错误 0`. The exit code is non-zero on errors, so it can gate CI. If a field genuinely cannot be explained from code or existing docs, write `待确认` rather than guessing. If the report says no controller was found, fix `src`/`srcRoots`/`controllerIncludes`/`scope` before proceeding.

### 4. Generate the document

```bash
python scripts/gen_api_doc.py [--out docs/api-doc.md] [--scope customer]
```

The generator resolves route paths from `@RequestMapping`/`@*Mapping`, unwraps the configured response envelope (`responseType` / `pageType`, auto-detected when omitted), expands DTO fields by dotted path, honours `@JsonProperty` / `@JSONField` wire names, and derives examples from `@Pattern`, enum-style `@ApiModelProperty` values, documented date formats and field defaults.

Output structure, table columns and example-derivation rules are specified in `references/doc-structure.md`.

### 5. Guard against leakage

The generator self-checks before writing: section counts, required tables, Python null leakage, and an internal-identifier blacklist (`internalMarkers`, default: `Controller`, `ServiceImpl`, `*VO`, `*DTO`, `*Enum`, `Feign`, `@apiScope`, `@apiName`, `@apiDesc`). If the check fails, fix the Javadoc or tune `internalMarkers`/`internalRemarkTags`; never relax the check just to publish.

Also review for development jargon in Javadoc that reaches customers (for example 懒加载, 兜底, 下游, 网关, 消息队列, 序列化) and rewrite it in business terms.

### 6. Verify and iterate

Spot-check at least: the overview table (names, paths), one paged interface (pagination fields), one nested object interface (dotted paths), the push payload section (wire names such as `@JsonProperty` renames), and the error-code table. Regenerate after every Javadoc change so the doc and code never drift.

## Adapting to a New Project (checklist)

1. `api-doc.config.json`: point `src`/`srcRoots` at the Java roots; set `responseType` / `pageType` / `pageListField` / `pageParams` to the project's own envelope names.
2. Run the linter; the first run tells you which classes it treats as controllers and how large the type closure is.
3. Add `@apiScope` / `@apiName` / `@apiDesc` to the route methods that belong in this document (see `references/javadoc-conventions.md`).
4. Register push payload classes in `extraTypes` + `pushTopics`; they are invisible otherwise.
5. Fill `auth`, `specialSamples` / `nameSamples`, and `errorCodeFiles` / `errorCodePrefixes` to match the project.
6. Generate, spot-check, then wire `python scripts/javadoc_lint.py` into CI as a gate.

## Bundled Resources

- `scripts/javadoc_lint.py` — Javadoc completeness linter; config-driven, exits non-zero on errors.
- `scripts/gen_api_doc.py` — Markdown API document generator with built-in self-check; imports `javadoc_lint` for parsing.
- `references/javadoc-conventions.md` — required tag contract, field documentation rules, do/don't examples, scope classification.
- `references/doc-structure.md` — output document standard: sections, tables, type mapping, example derivation, quality checklist.
- `assets/api-doc.config.json` — configuration template with every supported key.
