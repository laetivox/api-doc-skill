#!/usr/bin/env python3
"""Spring MVC / Spring Boot 接口 Javadoc 完整性扫描器（接口文档前置校验，与具体项目无关）。

扫描范围：配置指定的源码根目录下，方法 Javadoc 标注了 `@apiScope <scope>` 的控制器
（按 `@RestController` / `@Controller` 注解识别，不依赖目录或包名命名），以及这些方法
签名/返回值直接或间接引用到的 DTO。

检查项：
  1. 控制器类必须有类注释
  2. 每个路由方法必须有方法注释，正文不得为空
  3. 每个路由方法必须有且仅有一个 @apiScope，且取值在合法集合内
  4. 每个路由方法必须有 @apiName（接口文档标题）
  5. @param 必须与方法参数名逐一对应（不多不少），描述不得为空
  6. 非 void 方法必须有 @return
  7. DTO 类必须有类注释，实例字段必须有写在字段上方的 Javadoc（不得用行尾 // 注释）

配置：仓库根目录的 api-doc.config.json（可选；换项目时按需调整，见 SKILL.md 配置表）
  {"srcRoots": ["src/main/java"], "scope": "common", "extraTypes": ["ApiResponse"]}

退出码：0 通过；1 存在错误。
用法：python javadoc_lint.py [--root .] [--config api-doc.config.json] [--scope common]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

# 所有默认值集中在此：换项目时只改 api-doc.config.json，不改脚本
DEFAULT_CONFIG = {
    # —— 扫描范围 ——
    "src": "src/main/java",           # 单模块源码根目录
    "srcRoots": [],                   # 多模块时显式列出（优先于 src）
    "controllerIncludes": [],         # 可选：仅当类注解未标注时，用路径关键字兜底识别控制器
    "extraTypes": [],                 # 不在控制器签名上、但同样对外的结构（推送 payload 等）
    # —— 文档筛选 ——
    "scope": "common",                # 本次收录的 @apiScope 取值；"all" 表示全部合法取值
    "scopes": ["common", "customer"], # 合法的 @apiScope 取值集合
    # —— 文档外观 ——
    "title": "接口文档",
    "intro": "",
    "output": "docs/api-doc.md",
    "version": "",                    # 留空则取 git tag，再兜底 v1.0.0
    "apiPrefix": "",                  # 接口统一前缀（仅用于说明文案）
    "controllerOrder": [],            # 控制器输出顺序（未列出的排后面，按名称）
    # —— 响应包装（留空则自动探测）——
    "responseType": "",
    "responseTypePatterns": ["^ApiResponse$", "^ApiResult$", "^Result$", "^R$", "^Response$", "Response$"],
    "pageType": "",
    "pageTypePatterns": ["^PageResponse$", "^PageResult$", "^PageInfo$", "^PageData$", "^Page$"],
    "pageListField": "dataList",      # 分页结构中承载列表的字段名
    "pageParams": ["pageNum", "showNum"],
    "pageStart": 1,
    # —— 认证（按项目实际鉴权方式填写）——
    "auth": {},
    # —— 推送 ——
    "pushTopics": [],                 # [code, 主题名, 说明, payload 类名] 或扩展 8 元组
    "pushTypeField": "typeName",
    "pushRules": [],                  # 6.x 订阅与投递规则（Markdown 行，原样输出）
    "pushCallbackVerify": [],         # 6.x 回调验签（Markdown 行，原样输出）
    "pushMessageSections": [],        # 6.x 报文说明：[{title, lines}, ...]
    # —— 可选章节：未配置则整节不产出 ——
    "organization": [],               # 1.4 接口组织方式：[[形态, 接口, 数据集参数, 说明], ...]
    "organizationNote": "",           # 1.4 表前说明文字
    "organizationTail": "",           # 1.4 表后说明文字
    "datasets": [],                   # 5.x 数据集与字段字典：[{id, name, desc, kind, fields|model, ...}]
    "identifiers": [],                # 5.x.2 标识约定：[[标识, 稳定性与用途], ...]
    "retryPolicy": [],                # 7.1 重试策略：[[场景, 约定], ...]
    "checklist": [],                  # 联调清单：[{title, intro, rows: [[编号, 场景, 预期], ...]}, ...]
    "faq": [],                        # 常见问题：[[问题, 回答], ...]
    "blocks": {},                     # 按小节标题覆盖正文：{"适用范围": ["markdown 行", ...]}
    "tocDepth": 1,                    # 目录层级：1 只列章，2 同时列 ### 小节
    "checklistIntro": "",             # 联调清单导语
    "pushIntro": None,                # 推送章节导语；null 用默认句，"" 不输出
    # —— 示例值 ——
    "specialSamples": {},             # 按字段名固定示例值（优先于一切推导）
    "nameSamples": {},                # 按字段名（小写）固定示例值，如 {"orderno": "..."}
    "sampleYear": 0,                  # 示例年份，0 表示取当前年份
    "envelopeSamples": {},            # 覆盖外层包装字段的示例值，如 {"message": "success"}
    # —— 错误码 ——
    "errorCodeFiles": ["ExceptionEnum.java", "ResultCode.java", "ErrorCode.java"],
    "errorCodePattern": r'^\s*[A-Za-z_]\w*\s*\(\s*"(\d+)"\s*,\s*"([^"]+)"',
    "errorCodePrefixes": [],          # 只收录这些前缀的码段，空表示全部
    "errorCodeNote": "",
    # —— 其他 ——
    "scopeDesc": "面向全部客户",
    "boundaryNotes": [],
    "internalMarkers": (r"Controller|ServiceImpl|\b\w+VO\b|\b\w+DTO\b|\b\w+Enum\b"
                        r"|Feign|@apiScope|@apiName|@apiDesc"),
    "internalRemarkTags": [],         # 注释中只对开发有意义、需从文档剔除的备注前缀
}

ROOT_MARKERS = ("pom.xml", "build.gradle", "build.gradle.kts", "settings.gradle",
                "settings.gradle.kts", "src/main/java", ".git")


def find_root(start: Path | None = None) -> Path:
    """从起始目录向上找仓库根（含构建文件 / src/main/java / .git 的目录）。"""
    here = (start or Path.cwd()).resolve()
    if (here / "api-doc.config.json").is_file():
        return here
    for candidate in [here, *here.parents]:
        if any((candidate / m).exists() for m in ROOT_MARKERS):
            return candidate
    return here


def find_source_roots(root: Path, config: dict) -> list[Path]:
    """定位源码根目录：优先 srcRoots 配置，其次 src，最后扫描多模块约定目录。"""
    configured = config.get("srcRoots") or []
    if configured:
        return [root / p for p in configured]
    single = root / config.get("src", "src/main/java")
    if single.is_dir():
        return [single]
    found = sorted({p for p in root.glob("*/src/main/java") if p.is_dir()})
    if found:
        return found
    return [single]


def load_config(root: Path, config_path: Path | None = None) -> dict:
    config = json.loads(json.dumps(DEFAULT_CONFIG))  # 深拷贝，避免修改默认常量
    path = Path(config_path) if config_path else root / "api-doc.config.json"
    if path.is_file():
        config.update(json.loads(path.read_text(encoding="utf-8")))
    return config


def init(root: str | None = None, config_path: str | None = None,
         scope: str | None = None) -> None:
    """（重新）初始化全局配置；gen_api_doc 与命令行入口共用。"""
    global ROOT, CONFIG, SRCS, SRC
    ROOT = Path(root).resolve() if root else find_root()
    CONFIG = load_config(ROOT, Path(config_path) if config_path else None)
    if scope:
        CONFIG["scope"] = scope
    SRCS = find_source_roots(ROOT, CONFIG)
    SRC = SRCS[0]


ROOT = find_root()
CONFIG = load_config(ROOT)
SRCS = find_source_roots(ROOT, CONFIG)
SRC = SRCS[0]

MODIFIERS = r"(?:public|private|protected|static|final|abstract|synchronized|native|transient|volatile|default)"
DOC_RE = re.compile(r"/\*\*.*?\*/", re.S)
TYPE_NAME_RE = re.compile(r"\b[A-Z][A-Za-z0-9_$]*\b")
IMPORTS: dict[Path, dict[str, str]] = {}

CONTROLLER_ANNOTATION_RE = re.compile(r"@(RestController|Controller)\b")
ROUTE_VERB_RE = re.compile(r"@(Post|Get|Put|Delete|Patch)Mapping\b")
METHOD_VERB_RE = re.compile(r"method\s*=\s*RequestMethod\.(\w+)")


# --------------------------------------------------------------------------- #
# Java 源码解析（正则 + 掩码，够用即可，不追求完整语法树）
# --------------------------------------------------------------------------- #
def mask_java(text: str) -> str:
    """把注释、字符串/字符字面量替换为空格，保留长度与换行，便于按偏移做正则。"""
    out = list(text)
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c == "/" and i + 1 < n:
            if text[i + 1] == "/":
                while i < n and text[i] != "\n":
                    out[i] = " "
                    i += 1
                continue
            if text[i + 1] == "*":
                end = text.find("*/", i + 2)
                end = n if end < 0 else end + 2
                for j in range(i, end):
                    if text[j] != "\n":
                        out[j] = " "
                i = end
                continue
        if c in "\"'":
            quote = c
            out[i] = " "
            i += 1
            while i < n:
                if text[i] == "\\":
                    if text[i] != "\n":
                        out[i] = " "
                    i += 1
                    if i < n and text[i] != "\n":
                        out[i] = " "
                    i += 1
                    continue
                if text[i] == quote:
                    out[i] = " "
                    i += 1
                    break
                if text[i] != "\n":
                    out[i] = " "
                i += 1
            continue
        i += 1
    return "".join(out)


def strip_annotations(text: str) -> str:
    """去掉参数上的注解（含括号实参）。"""
    return re.sub(r"@[\w.$]+(?:\([^()]*\))?", " ", text).strip()


def parse_doc(doc: str) -> tuple[str, dict[str, list[str]]]:
    """拆 Javadoc：返回（正文, {标签: [值...]}）。多行标签会拼接。"""
    if not doc:
        return "", {}
    body: list[str] = []
    tags: dict[str, list[str]] = {}
    last: str | None = None
    for raw in doc.splitlines():
        line = raw.strip()
        if line.startswith("/**"):
            line = line[3:]
        if line.endswith("*/"):
            line = line[:-2]
        line = line.lstrip("*").strip()
        if not line:
            continue
        m = re.match(r"@(\w+)\s*(.*)", line)
        if m:
            last = m.group(1)
            tags.setdefault(last, []).append(m.group(2).strip())
        elif last:
            tags[last][-1] = (tags[last][-1] + " " + line).strip()
        else:
            body.append(line)
    return "\n".join(body).strip(), tags


@dataclass
class JavaField:
    name: str
    type: str
    doc: str | None
    annotations: str
    line: int
    is_static: bool = False
    default: str | None = None


@dataclass
class JavaParam:
    name: str
    type: str
    annotations: str = ""


@dataclass
class JavaMethod:
    name: str
    return_type: str
    params: list[JavaParam]
    doc: str | None
    annotations: str
    line: int


@dataclass
class JavaClass:
    name: str
    kind: str
    doc: str | None
    fields: list[JavaField] = field(default_factory=list)
    methods: list[JavaMethod] = field(default_factory=list)
    extends: str | None = None
    path: Path | None = None
    outer: str | None = None
    annotations: str = ""
    type_params: list[str] = field(default_factory=list)


def _find_doc(masked: str, doc_ends: dict[int, str], decl_start: int) -> str | None:
    """从声明位置向前跳过注解/空白，找紧邻的 Javadoc。"""
    pos = decl_start
    while pos > 0:
        # 掩码里的 Javadoc 是空白，必须逐字符回退并随时比对结束位置
        if pos in doc_ends:
            return doc_ends[pos]
        if masked[pos - 1].isspace():
            pos -= 1
            continue
        if masked[pos - 1] == ")":
            depth, j = 0, pos - 1
            while j >= 0:
                if masked[j] == ")":
                    depth += 1
                elif masked[j] == "(":
                    depth -= 1
                    if depth == 0:
                        break
                j -= 1
            if j < 0:
                return None
            k = j - 1
            while k >= 0 and (masked[k].isalnum() or masked[k] in "._$"):
                k -= 1
            if k >= 0 and masked[k] == "@":
                pos = k
                continue
            return None
        # 无参注解 @Data / @NotNull
        head = masked[:pos].rstrip()
        m = re.search(r"@[\w.$]+$", head)
        if m:
            pos = m.start()
            continue
        return None


def _read_signature(masked: str, start: int) -> tuple[str, int]:
    """读取一条声明：到深度 0 的 ';' 或 '{' 为止。"""
    i, depth = start, 0
    while i < len(masked):
        ch = masked[i]
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        elif depth == 0 and ch in ";{":
            return masked[start : i + 1], i + 1
        i += 1
    return masked[start:], len(masked)


def _block_end(masked: str, open_pos: int) -> int:
    depth = 0
    for i in range(open_pos, len(masked)):
        if masked[i] == "{":
            depth += 1
        elif masked[i] == "}":
            depth -= 1
            if depth == 0:
                return i
    return len(masked)


def _split_params(text: str) -> list[str]:
    """按顶层逗号切参数（注解实参里的逗号不算）。"""
    parts, buf, depth = [], [], 0
    for ch in text:
        if ch in "(<[":
            depth += 1
        elif ch in ")>]":
            depth -= 1
        if ch == "," and depth == 0:
            parts.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
    if "".join(buf).strip():
        parts.append("".join(buf))
    return parts


def parse_file(path: Path) -> list[JavaClass]:
    text = path.read_text(encoding="utf-8")
    masked = mask_java(text)
    doc_ends = {m.end(): m.group(0) for m in DOC_RE.finditer(text)}

    classes: list[JavaClass] = []
    spans: list[tuple[int, int, JavaClass]] = []
    decl_starts: list[int] = []
    cursor = 0
    offset = 0
    lines = masked.splitlines()

    for idx, line in enumerate(lines):
        line_start = offset
        offset += len(line) + 1
        if not re.match(rf"\s*(?:{MODIFIERS}\b|class\b|interface\b|enum\b)", line):
            continue
        if not re.match(rf"\s*(?:{MODIFIERS}\s+)*(?:class|interface|enum)\b|\s*(?:public|private|protected)\b", line):
            continue
        decl_start = line_start + (len(line) - len(line.lstrip()))
        sig, sig_end = _read_signature(masked, decl_start)
        if not sig.strip():
            continue
        doc = _find_doc(masked, doc_ends, decl_start)
        ann = text[cursor:decl_start]
        decl_starts.append(decl_start)

        class_m = re.search(
            r"\b(class|interface|enum)\s+(\w+)\s*(?:<([^>]*)>)?\s*"
            r"(?:extends\s+([\w<>,.\[\]\s]+?))?\s*"
            r"(?:implements\s+[\w<>,.\[\]\s]+?)?\s*(?:\{|$)",
            sig,
        )
        if class_m:
            cls = JavaClass(
                name=class_m.group(2),
                kind=class_m.group(1),
                doc=doc,
                extends=(class_m.group(4) or "").strip() or None,
                path=path,
                annotations=ann,
                type_params=[p.strip() for p in (class_m.group(3) or "").split(",") if p.strip()],
            )
            open_pos = masked.find("{", decl_start)
            end = _block_end(masked, open_pos) if open_pos >= 0 else len(masked)
            classes.append(cls)
            spans.append((decl_start, end, cls))
            cursor = open_pos + 1 if open_pos >= 0 else sig_end
            continue

        # 带初始化的字段（= new ArrayList<>()）也含括号，需先按 '=' 位置排除
        first_paren = sig.find("(")
        first_eq = sig.find("=")
        is_method = first_paren >= 0 and (first_eq < 0 or first_paren < first_eq)
        if is_method:
            open_idx = sig.index("(")
            close_idx = sig.rindex(")")
            name_m = re.search(r"(\w+)\s*$", sig[:open_idx])
            if not name_m:
                cursor = sig_end
                continue
            name = name_m.group(1)
            prefix = strip_annotations(sig[: name_m.start()])
            prefix = re.sub(rf"^{MODIFIERS}\s+", "", prefix).strip()
            params = []
            for raw in _split_params(sig[open_idx + 1 : close_idx]):
                clean = strip_annotations(raw)
                clean = re.sub(rf"^{MODIFIERS}\s+", "", clean).strip()
                if not clean:
                    continue
                nm = re.search(r"(\w+)\s*$", clean)
                if nm:
                    params.append(
                        JavaParam(nm.group(1), clean[: nm.start()].strip(), raw)
                    )
            method = JavaMethod(name, prefix, params, doc, ann, idx + 1)
            owner = _innermost(spans, decl_start)
            if owner:
                owner.methods.append(method)
            cursor = sig_end
            continue

        # 字段
        body = sig.rstrip(";").strip()
        name_m = re.search(r"(\w+)\s*(?:=.*)?$", body, re.S)
        if not name_m:
            cursor = sig_end
            continue
        fname = name_m.group(1)
        ftype = re.sub(rf"^{MODIFIERS}\s+", "", body[: name_m.start()]).strip()
        ftype = re.sub(rf"\b{MODIFIERS}\b", " ", ftype).strip()
        ftype = re.sub(r"\s+", " ", ftype)
        default = re.search(r"=\s*(.+)$", body, re.S)
        jf = JavaField(
            fname,
            ftype,
            doc,
            ann,
            idx + 1,
            bool(re.search(r"\bstatic\b", body)),
            default.group(1).strip() if default else None,
        )
        owner = _innermost(spans, decl_start)
        if owner:
            owner.fields.append(jf)
        cursor = sig_end

    return classes


def _innermost(spans: list[tuple[int, int, JavaClass]], pos: int) -> JavaClass | None:
    best = None
    for start, end, cls in spans:
        if start <= pos <= end:
            if best is None or (end - start) < (best[1] - best[0]):
                best = (start, end, cls)
    return best[2] if best else None


def index_project() -> tuple[dict[str, list[JavaClass]], list[tuple[Path, str]]]:
    """类名 -> 定义列表（同名类可能分布在多个包/内部类），附（文件, 原文）用于错误码等扫描。"""
    index: dict[str, list[JavaClass]] = {}
    raw: list[tuple[Path, str]] = []
    IMPORTS.clear()
    for src in SRCS:
        if not src.is_dir():
            print(f"[WARN ] 源码目录不存在，已跳过：{src}")
            continue
        for path in sorted(src.rglob("*.java")):
            text = path.read_text(encoding="utf-8")
            raw.append((path, text))
            for m in re.finditer(r"^\s*import\s+([\w.]+)\.([A-Z]\w*)\s*;", mask_java(text), re.M):
                IMPORTS.setdefault(path, {})[m.group(2)] = m.group(1).replace(".", "/") + "/" + m.group(2) + ".java"
            for cls in parse_file(path):
                index.setdefault(cls.name, []).append(cls)
    return index, raw


# --------------------------------------------------------------------------- #
# 控制器 / 路由识别（只认 Spring 标准注解，不认目录或包名）
# --------------------------------------------------------------------------- #
def is_controller(cls: JavaClass, includes: list[str] | None = None) -> bool:
    """优先按 @RestController/@Controller 识别；includes 仅在无注解时按路径兜底。"""
    if CONTROLLER_ANNOTATION_RE.search(cls.annotations or ""):
        return True
    if includes and cls.path:
        posix = cls.path.as_posix().lower()
        return any(str(key).lower() in posix for key in includes)
    return False


def route_verb(annotations: str) -> str | None:
    """路由方法的 HTTP 动词；@RequestMapping 未声明 method 时用 defaultVerb。"""
    text = annotations or ""
    m = ROUTE_VERB_RE.search(text)
    if m:
        return m.group(1).upper()
    if "@RequestMapping" in text:
        m = METHOD_VERB_RE.search(text)
        return m.group(1).upper() if m else CONFIG.get("defaultVerb", "GET")
    return None


def collect_controllers(
    index: dict[str, list[JavaClass]], includes: list[str] | None = None
) -> list[JavaClass]:
    """项目内进入本次文档的控制器：控制器注解 + @apiScope 命中 scope。"""
    result: list[JavaClass] = []
    for entries in index.values():
        for cls in entries:
            if cls.kind != "class" or not is_controller(cls, includes):
                continue
            if any(in_scope(scope_of(m)) for m in cls.methods):
                result.append(cls)
    result.sort(key=lambda c: (c.path.as_posix() if c.path else "", c.name))
    return result


# --------------------------------------------------------------------------- #
# 扫描
# --------------------------------------------------------------------------- #
def referenced_types(type_text: str) -> list[str]:
    return TYPE_NAME_RE.findall(type_text)


def resolve(name: str, index: dict[str, list[JavaClass]], path: Path | None) -> JavaClass | None:
    """同名类按 import 全路径 -> 同文件内部类 -> 首个定义的顺序解析。"""
    candidates = index.get(name)
    if not candidates:
        return None
    imported = IMPORTS.get(path, {}).get(name) if path else None
    if imported:
        for cls in candidates:
            if cls.path and cls.path.as_posix().endswith(imported):
                return cls
    for cls in candidates:
        if cls.path == path:
            return cls
    return candidates[0]


def closure(
    roots: list[tuple[str, Path | None]], index: dict[str, list[JavaClass]]
) -> dict[str, JavaClass]:
    seen: dict[str, JavaClass] = {}
    queue = list(roots)
    while queue:
        name, owner = queue.pop()
        if name in seen:
            continue
        cls = resolve(name, index, owner)
        if cls is None:
            continue
        seen[name] = cls
        if cls.extends:
            queue.extend((t, cls.path) for t in referenced_types(cls.extends))
        # 只递归字段类型：DTO 里的静态转换方法（from(dto)）不属于对外契约
        for f in cls.fields:
            queue.extend((t, cls.path) for t in referenced_types(f.type))
    return seen


def scope_of(method: JavaMethod) -> str | None:
    _, tags = parse_doc(method.doc or "")
    values = tags.get("apiScope") or []
    return values[0].strip() if values else None


def valid_scopes() -> list[str]:
    return list(CONFIG.get("scopes") or ["common", "customer"])


def in_scope(scope: str | None) -> bool:
    wanted = CONFIG.get("scope", "common")
    if wanted == "all":
        return scope in valid_scopes()
    return scope == wanted


def check() -> int:
    index, _raw = index_project()
    controllers = collect_controllers(index, CONFIG.get("controllerIncludes"))

    issues: list[str] = []
    errors = warnings = 0

    def error(msg: str) -> None:
        nonlocal errors
        errors += 1
        issues.append(f"[ERROR] {msg}")

    def warn(msg: str) -> None:
        nonlocal warnings
        warnings += 1
        issues.append(f"[WARN ] {msg}")

    if not controllers:
        error("未发现任何控制器：请检查 api-doc.config.json 的 src/srcRoots、"
              "controllerIncludes，以及方法 Javadoc 上的 @apiScope 取值")

    scopes = valid_scopes()
    roots: list[tuple[str, Path | None]] = [(t, None) for t in CONFIG.get("extraTypes") or []]
    for cls in controllers:
        where = cls.path.name if cls.path else cls.name
        body, _ = parse_doc(cls.doc or "")
        if not body:
            error(f"{where}:{cls.name} 缺少类注释")
        for m in cls.methods:
            if route_verb(m.annotations) is None:
                continue
            loc = f"{where}:{m.name}"
            mbody, mtags = parse_doc(m.doc or "")
            if not m.doc:
                error(f"{loc} 缺少方法注释")
            elif not mbody:
                warn(f"{loc} 方法注释正文为空")
            scope = mtags.get("apiScope", [])
            if len(scope) != 1 or scope[0] not in scopes:
                error(f"{loc} @apiScope 必须且只能有一个，取值为 {'/'.join(scopes)}"
                      f"（当前：{scope or '缺失'}）")
            if not mtags.get("apiName") or not mtags["apiName"][0].strip():
                error(f"{loc} 缺少 @apiName（接口文档标题）")
            declared = [p.name for p in m.params]
            documented = [v.split()[0] for v in mtags.get("param", []) if v.split()]
            missing = [p for p in declared if p not in documented]
            extra = [p for p in documented if p not in declared]
            if missing:
                error(f"{loc} 缺少 @param：{', '.join(missing)}")
            if extra:
                error(f"{loc} 多余的 @param：{', '.join(extra)}")
            for tag in mtags.get("param", []):
                if len(tag.split()) < 2:
                    warn(f"{loc} @param {tag.split()[0] if tag.split() else ''} 描述为空")
            if m.return_type != "void" and not mtags.get("return"):
                error(f"{loc} 缺少 @return")
            if mtags.get("return") and mtags["return"][0].strip() in ("", "返回结果", "结果"):
                warn(f"{loc} @return 描述过于笼统")
            for t in referenced_types(m.return_type) + [t for p in m.params for t in referenced_types(p.type)]:
                roots.append((t, cls.path))

    scope = closure(roots, index)
    source_lines = {
        p: p.read_text(encoding="utf-8").splitlines()
        for p in {c.path for c in scope.values() if c.path}
    }
    for name, cls in sorted(scope.items()):
        body, _ = parse_doc(cls.doc or "")
        where = cls.path.name if cls.path else name
        if not body:
            error(f"{where}:{name} 缺少类注释")
        for f in cls.fields:
            if f.is_static or f.name == "serialVersionUID":
                continue
            if f.doc is None:
                error(f"{where}:{name}.{f.name} 字段缺少上方 Javadoc")
                continue
            fbody, _ = parse_doc(f.doc)
            if not fbody:
                warn(f"{where}:{name}.{f.name} 字段注释正文为空")
            raw = source_lines[cls.path][f.line - 1]
            if "//" in raw:
                warn(f"{where}:{name}.{f.name} 字段说明用了行尾注释，应写在字段上方")

    print(f"== 接口 Javadoc 扫描（scope={CONFIG.get('scope')}）==")
    print(f"源码根目录: {', '.join(str(p) for p in SRCS)}")
    print(f"Controller: {', '.join(c.name for c in controllers) or '（未发现）'}")
    print(f"类型范围: {len(scope)} 个（Controller 签名递归 + extraTypes）")
    print(f"问题: {len(issues)} 条（错误 {errors}，警告 {warnings}）")
    for line in issues:
        print(line)
    return 0 if errors == 0 else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="接口 Javadoc 完整性扫描")
    parser.add_argument("--root", default=None, help="仓库根目录（默认自动向上查找）")
    parser.add_argument("--config", default=None, help="配置文件路径（默认 <root>/api-doc.config.json）")
    parser.add_argument("--scope", default=None, help="覆盖配置中的 scope")
    args = parser.parse_args(argv)
    init(args.root, args.config, args.scope)
    return check()


if __name__ == "__main__":
    sys.exit(main())
