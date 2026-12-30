---
name: api-doc
description: This skill should be used when generating, updating or auditing customer-facing API documentation for a backend service in any stack (Java/Spring, Node/NestJS/Express, Python/FastAPI/Django/Flask, Go, .NET, PHP/Laravel, Ruby...). It defines a stack-independent documentation contract (scope/name/description markers plus field-level descriptions in source), enforces a completeness gate before publishing, and emits a standardized Markdown API document with request/response field tables, examples, optional push/webhook payloads, error codes and a quick-reference index. Bundled scripts automate both steps for Java/Spring projects.
---

# API Doc Generator

## Purpose

Turn backend source code (routes + request/response models) into a customer-facing Markdown API document. The only facts are the source comments and the code itself — never invent business rules, ranges, enum values or error codes.

The workflow is stack-independent: the contract lives in source comments, the gate is a checklist executed by the agent over the codebase, and the output format is one standard. For Java/Spring the bundled scripts automate lint and generation; other stacks follow the same workflow manually (see `references/stack-recipes.md` for per-stack scanning recipes).

## When to Use

Use when asked to:

- Produce or refresh an interface/API document (通用接口文档, 开放接口文档, 客户接口文档) for a backend service.
- Add or repair the doc comments that feed that document.
- Audit whether documentation coverage is sufficient before publishing an API doc.

Do not use for authoring OpenAPI/Swagger annotations (a different artifact), or for documenting internal-only admin APIs unless a customer-facing document is really requested.

## Non-negotiable Rules

1. Code and source comments are the only facts. Anything that cannot be confirmed from them is written as `待确认`.
2. Every endpoint, parameter and field that appears in the document must have a source comment. Missing comment → fix the comment, not the document.
3. Customer documents never expose class/module names, package names, framework names, internal service names or internal jargon.
4. Publish only after the completeness gate (step 3) reports zero errors and the leakage check (step 5) passes.

## Workflow

### 0. Detect the stack and the API surface

Identify: language + framework, route definitions, request/response models, serialization rules (wire names, date formats), auth mechanism, error-code source, and whether async push/webhook payloads exist. `references/stack-recipes.md` has concrete recipes per stack.

Write down a short plan before editing: which files hold routes, which hold models, how JSON names are produced, how the response envelope is shaped.

### 1. Fix the document scope

Decide what belongs to this document and record the rule:

- scope value(s) — e.g. `common` (通用接口) / `customer` (客户专用);
- discovery rule — prefer a scope marker on each route (see step 2); if the codebase must not be touched, use an explicit route allowlist instead and say so in the document's 内容边界.

### 2. Establish the contract in source

Full contract and per-language syntax: `references/doc-contract.md`. In short, every in-scope route carries three markers — scope (required), name (required), description (optional, falls back to the comment body) — and every field of every request/response model carries a description **above the declaration** (trailing line comments don't count).

```java
/**
 * 分页查询订单
 *
 * @param input 查询条件：商户ID必填，时间范围可选
 * @return 订单分页数据，按创建时间倒序
 * @apiName 查询订单列表
 * @apiDesc 按商户与时间范围分页查询订单
 * @apiScope common
 */
```

The same three markers expressed in JSDoc / Python docstrings / Go comments / C# XML docs / PHP DocBlocks are tabulated in `references/doc-contract.md`.

### 3. Inventory and repair (gate 1)

Enumerate every in-scope endpoint, then walk endpoint comment → params → request model → response model → nested models. Report and fix:

- missing endpoint comment, name marker, or scope marker (duplicated / outside the legal set);
- `param` descriptions missing or not matching the real parameter names;
- missing return description on non-void endpoints;
- model classes without a class comment, fields without an above-declaration comment.

Repair comments only — never change signatures, annotations, field names, serialization settings or logic. Repeat until the inventory reports 0 errors.

For Java/Spring run `python scripts/javadoc_lint.py` instead of doing this by hand (`references/java-spring.md`).

### 4. Generate the document

Follow `references/doc-structure.md` exactly: section skeleton, the fixed four-part block per endpoint, dotted-path tables for nested objects, example derivation order, pagination, push payloads, error codes, quick-reference index.

Optional sections are configuration-driven (omit the key and the section is dropped, chapter numbers shift up): `organization` (接口组织方式), `auth.headers` / `auth.signature` (签名约定), `datasets` / `identifiers` (数据集与字段字典), `pushRules` / `pushCallbackVerify` (投递规则与回调验签), `retryPolicy` (重试策略), `checklist` (联调清单), `faq` (常见问题). The config keys and shapes are tabulated in `references/java-spring.md`.

Keep one canonical file per document scope and regenerate after every comment change so document and code never drift.

For Java/Spring, `python scripts/gen_api_doc.py` emits the file from the Javadoc contract.

### 5. Guard against leakage (gate 2)

Scan the generated text for: type/file names ending in Controller/Service/VO/DTO/Enum (or stack equivalents such as Schema/Serializer/Handler), source markers (`@apiScope`, `@apiName`, ...), package/module names, framework names, internal service or middleware names, and development jargon (懒加载, 兜底, 下游, 网关, 消息队列, 序列化, cache, serializer, DTO...). Rewrite in business terms.

### 6. Verify and iterate

Spot-check at least: the overview table (names + paths), one paged endpoint (pagination fields), one nested-object endpoint (dotted paths), one push/webhook payload (wire names), the error-code table, and one request example that is copy-pastable. Regenerate after every change.

## Bundled Resources

- `references/doc-contract.md` — stack-independent documentation contract: markers, field rules, enum/sample derivation, wire names, per-language syntax.
- `references/doc-structure.md` — output standard: sections, tables, examples, desensitization, delivery checklist.
- `references/stack-recipes.md` — how to find routes, models, required fields, wire names and error codes in Spring Boot, NestJS/Express, FastAPI/Django/Flask, Go, .NET, Laravel.
- `references/java-spring.md` — Java/Spring accelerator: script usage, full configuration reference, limitations.
- `scripts/javadoc_lint.py`, `scripts/gen_api_doc.py`, `assets/api-doc.config.json` — optional automation for Java/Spring only; other stacks ignore them.
