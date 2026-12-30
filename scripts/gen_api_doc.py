#!/usr/bin/env python3
"""根据 Java 源码 Javadoc 生成对客接口文档（与具体项目无关，全部差异走配置）。

数据来源：
  - 控制器（按 @RestController / @Controller 识别）上的 @RequestMapping / @XxxMapping -> 路径与方法
  - 控制器类/方法 Javadoc + @param/@return/@apiName/@apiDesc -> 接口说明
  - 入参/出参 DTO 的字段 Javadoc -> 字段表
  - 错误码枚举类（errorCodeFiles 配置） -> 错误码表

只收录方法 Javadoc 标注 `@apiScope <scope>` 的接口（默认 common）。

用法：
  python gen_api_doc.py [--out docs/api-doc.md] [--root .] [--config api-doc.config.json] [--scope common]

配置：仓库根目录的 api-doc.config.json（可选，见 SKILL.md 配置表）
  {
    "title": "接口文档",
    "apiPrefix": "/open-api",
    "output": "docs/api-doc.md",
    "controllerOrder": ["OrderController"],
    "responseType": "ApiResponse",
    "pageType": "PageResult",
    "pushTopics": [[1, "订单变更", "订单状态发生变化时推送", "OrderPushPayload"]],
    "specialSamples": {"callbackUrl": "https://example.com/callback"},
    "errorCodePrefixes": ["10", "11"]
  }
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import javadoc_lint as jl
from javadoc_lint import (
    JavaClass,
    JavaField,
    JavaMethod,
    collect_controllers,
    in_scope,
    index_project,
    parse_doc,
    parse_file,
    resolve,
    route_verb,
    scope_of,
)

API_PREFIX = ""
CONTROLLER_ORDER: list[str] = []
# JSON 中的标量类型（其余类型若能在源码中解析到，则视为结构体）
SCALARS = {
    "String", "Character", "char", "CharSequence",
    "Integer", "int", "Long", "long", "Short", "short", "Byte", "byte",
    "Double", "double", "Float", "float", "BigDecimal", "Number",
    "Boolean", "boolean",
    "LocalDateTime", "LocalDate", "LocalTime", "Date", "Instant",
    "OffsetDateTime", "ZonedDateTime", "Timestamp",
    "UUID", "Object",
}
PRIMITIVE_ALIAS = {
    "int": "Integer", "long": "Long", "short": "Short", "byte": "Byte",
    "double": "Double", "float": "Float", "boolean": "Boolean", "char": "String",
}
TIME_TYPES = ("LocalDateTime", "Date", "Instant", "OffsetDateTime", "ZonedDateTime", "Timestamp")
# 示例值里需要固定的字段（取值来自接口约定，不参与业务判断）
SPECIAL_SAMPLES: dict[str, object] = {}
NAME_SAMPLES: dict[str, object] = {}
ENVELOPE_SAMPLES: dict[str, object] = {}
SAMPLE_YEAR = ""
# 本文档承诺的推送主题：(code, 主题名, 说明, payload 类名)
PUSH_TOPICS: list[tuple] = []
TITLE = ""
ERROR_CODE_PREFIXES: tuple = ()
ERROR_CODE_FILES: list[str] = []
ERROR_CODE_PATTERN = ""
AUTH: dict = {}
RESPONSE_TYPE = ""
PAGE_TYPE = ""
PAGE_LIST_FIELD = ""
PAGE_PARAMS: list[str] = []
PAGE_START = 1
INTERNAL_MARKERS = re.compile(r"")
INTERNAL_REMARK_TAGS: list[str] = []
# ---- 可选章节（全部由配置驱动；未配置则整节省略，不产出空表）----
ORGANIZATION: list = []        # 1.4 接口组织方式：[[形态, 接口, 数据集参数, 说明], ...]
DATASETS: list = []            # 5.x 数据集与字段字典：[{id, name, desc, kind, model|fields, ...}, ...]
IDENTIFIERS: list = []         # 5.x.2 标识约定：[[标识, 稳定性与用途], ...]
PUSH_RULES: list[str] = []     # 6.x 订阅与投递规则（Markdown 行，原样输出）
PUSH_VERIFY: list[str] = []    # 6.x 回调验签（Markdown 行，原样输出）
PUSH_MESSAGE_SECTIONS: list = []  # 6.x 报文说明：[{title, lines}, ...]
RETRY_POLICY: list = []        # 7.1 重试策略：[[场景, 策略], ...]
CHECKLIST: list = []           # 九、联调清单：[{title, rows: [[编号, 场景, 预期], ...]}, ...]
FAQ: list = []                 # 十、常见问题：[[问题, 回答], ...]

INDEX: dict[str, list[JavaClass]] = {}
RAW: list[tuple[Path, str]] = []


def reload_config() -> None:
    """入口处刷新派生常量：所有项目差异都来自 javadoc_lint.CONFIG。"""
    global API_PREFIX, CONTROLLER_ORDER, SPECIAL_SAMPLES, NAME_SAMPLES, ENVELOPE_SAMPLES
    global SAMPLE_YEAR, PUSH_TOPICS, TITLE, ERROR_CODE_PREFIXES, ERROR_CODE_FILES
    global ERROR_CODE_PATTERN, AUTH, PAGE_LIST_FIELD, PAGE_PARAMS, PAGE_START
    global INTERNAL_MARKERS, INTERNAL_REMARK_TAGS
    global ORGANIZATION, DATASETS, IDENTIFIERS, PUSH_RULES, PUSH_VERIFY
    global PUSH_MESSAGE_SECTIONS
    global RETRY_POLICY, CHECKLIST, FAQ
    cfg = jl.CONFIG
    API_PREFIX = cfg.get("apiPrefix", "")
    CONTROLLER_ORDER = list(cfg.get("controllerOrder") or [])
    SPECIAL_SAMPLES = cfg.get("specialSamples") or {}
    NAME_SAMPLES = {str(k).lower(): v for k, v in (cfg.get("nameSamples") or {}).items()}
    ENVELOPE_SAMPLES = cfg.get("envelopeSamples") or {}
    SAMPLE_YEAR = str(cfg.get("sampleYear") or date.today().year)
    PUSH_TOPICS = [tuple(t) for t in (cfg.get("pushTopics") or [])]
    TITLE = cfg.get("title") or "接口文档"
    ERROR_CODE_PREFIXES = tuple(cfg.get("errorCodePrefixes") or ())
    ERROR_CODE_FILES = list(cfg.get("errorCodeFiles") or [])
    ERROR_CODE_PATTERN = cfg.get("errorCodePattern") or ""
    AUTH = cfg.get("auth") or {}
    PAGE_LIST_FIELD = cfg.get("pageListField") or "dataList"
    PAGE_PARAMS = list(cfg.get("pageParams") or [])
    PAGE_START = cfg.get("pageStart", 1)
    INTERNAL_MARKERS = re.compile(
        cfg.get("internalMarkers")
        or r"Controller|ServiceImpl|\b\w+VO\b|\b\w+DTO\b|\b\w+Enum\b|Feign|@apiScope|@apiName|@apiDesc"
    )
    INTERNAL_REMARK_TAGS = list(cfg.get("internalRemarkTags") or [])
    ORGANIZATION = list(cfg.get("organization") or [])
    DATASETS = list(cfg.get("datasets") or [])
    IDENTIFIERS = list(cfg.get("identifiers") or [])
    PUSH_RULES = list(cfg.get("pushRules") or [])
    PUSH_VERIFY = list(cfg.get("pushCallbackVerify") or [])
    PUSH_MESSAGE_SECTIONS = list(cfg.get("pushMessageSections") or [])
    RETRY_POLICY = list(cfg.get("retryPolicy") or [])
    CHECKLIST = list(cfg.get("checklist") or [])
    FAQ = list(cfg.get("faq") or [])


# --------------------------------------------------------------------------- #
# 文本处理
# --------------------------------------------------------------------------- #
def doc_body(doc: str | None) -> str:
    return parse_doc(doc or "")[0]


def clean_inline(text: str) -> str:
    text = text.replace("&gt;", ">").replace("&lt;", "<").replace("&amp;", "&")
    text = re.sub(r"<p>|</p>", " ", text)
    text = re.sub(r"\{@code\s+([^}]+)\}", r"`\1`", text)
    text = re.sub(r"\{@link\s+#?([^}\s]+)(?:\s+[^}]*)?\}", r"\1", text)
    text = re.sub(r"<[^>]+>", "", text)
    # 去掉只对开发有意义的备注（前缀由 internalRemarkTags 配置，如 "内部备注"）
    for tag in INTERNAL_REMARK_TAGS:
        text = re.split(rf"{re.escape(str(tag))}\s*[:：]", text)[0]
    text = text.replace("|", "\\|")
    return re.sub(r"\s+", " ", text).strip()


def doc_text(doc: str | None) -> str:
    return clean_inline(doc_body(doc))


def cell(text) -> str:
    return clean_inline(str(text)) if text is not None else ""


# --------------------------------------------------------------------------- #
# 类型工具
# --------------------------------------------------------------------------- #
def split_generic(text: str) -> list[str]:
    parts, buf, depth = [], [], 0
    for ch in text:
        if ch in "<([":
            depth += 1
        elif ch in ">)]":
            depth -= 1
        if ch == "," and depth == 0:
            parts.append("".join(buf).strip())
            buf = []
        else:
            buf.append(ch)
    if "".join(buf).strip():
        parts.append("".join(buf).strip())
    return parts


def arg_of(type_text: str, name: str) -> str | None:
    m = re.fullmatch(rf"\s*{name}\s*<(.+)>\s*", type_text or "")
    return m.group(1).strip() if m else None


def element_of(type_text: str) -> str | None:
    for container in ("List", "Set", "Collection"):
        inner = arg_of(type_text, container)
        if inner is not None:
            return inner
    return None


def base_name(type_text: str) -> str:
    text = re.sub(r"<.*>", "", type_text or "").strip()
    text = text.replace("[]", "").strip()
    return text.split(".")[-1]


def display_type(type_text: str) -> str:
    element = element_of(type_text)
    if element:
        return display_type(element) + "[]"
    if arg_of(type_text, "Map"):
        return "Object"
    name = base_name(type_text)
    # JSON 中没有日期类型，统一按字符串描述
    if name in ("LocalDateTime", "LocalDate", "LocalTime", "Date", *TIME_TYPES):
        return "String"
    if name in PRIMITIVE_ALIAS:
        return PRIMITIVE_ALIAS[name]
    if re.fullmatch(r"[A-Z]", name):  # 未绑定实参的泛型变量 T/K/V
        return "Object"
    if resolve_class(type_text) is not None:  # 项目内的结构体统一记为 Object，字段在下方展开
        return "Object"
    return name


def is_object(type_text: str) -> bool:
    name = base_name(element_of(type_text) or type_text)
    return name not in SCALARS and resolve_class(type_text) is not None


def all_fields(cls: JavaClass) -> list:
    fields = []
    if cls.extends:
        parent = resolve(base_name(cls.extends), INDEX, cls.path)
        if parent:
            fields.extend(all_fields(parent))
    fields.extend(f for f in cls.fields if not f.is_static and f.name != "serialVersionUID")
    return fields


def resolve_class(type_text: str, path: Path | None = None) -> JavaClass | None:
    """解析类型；`Outer.Inner` 形式优先取 Outer 文件内的内部类。"""
    base = re.sub(r"<.*>", "", type_text or "").strip().replace("[]", "")
    parts = [p.strip() for p in base.split(".") if p.strip()]
    if not parts:
        return None
    cls = resolve(parts[-1], INDEX, path)
    if len(parts) >= 2:
        outer = resolve(parts[-2], INDEX, path)
        if outer:
            nested = [c for c in INDEX.get(parts[-1], []) if c.path == outer.path]
            if nested:
                return nested[0]
    return cls


def resolve_fields(type_text: str, path: Path | None = None) -> list:
    """按实际泛型实参展开字段（PageResult<OrderItem> 的 dataList -> List<OrderItem>）。"""
    cls = resolve_class(type_text, path)
    if cls is None:
        return []
    args = split_generic(arg_of(type_text, cls.name) or "")
    mapping = dict(zip(cls.type_params, args))
    if not mapping:
        return all_fields(cls)
    pattern = re.compile(r"\b(" + "|".join(map(re.escape, mapping)) + r")\b")
    return [
        JavaField(
            f.name,
            pattern.sub(lambda m: mapping[m.group(1)], f.type),
            f.doc,
            f.annotations,
            f.line,
            f.is_static,
            f.default,
        )
        for f in all_fields(cls)
    ]


def wire_name(field) -> str:
    """JSON 字段名：@JsonProperty / @JSONField 重命名优先，否则用字段名。"""
    for pattern in (r'@JsonProperty\(\s*"([^"]+)"', r'@JSONField\(\s*name\s*=\s*"([^"]+)"'):
        m = re.search(pattern, field.annotations or "")
        if m:
            return m.group(1)
    return field.name


def required(field) -> bool:
    return bool(re.search(r"@(NotNull|NotBlank|NotEmpty)\b", field.annotations or ""))


def enrich(default: str | None, desc: str) -> str:
    if default and "默认" not in desc and re.fullmatch(r"-?\d+|true|false", default.strip()):
        return f"{desc}（默认 {default.strip()}）"
    return desc


# --------------------------------------------------------------------------- #
# 路径解析
# --------------------------------------------------------------------------- #
def mapping_value(annotations: str, kind: str) -> str | None:
    """取 @XxxMapping 的路径：优先 value/path=，其次第一个字符串字面量。"""
    text = annotations or ""
    m = re.search(rf"@{kind}\s*\(", text)
    if not m:
        return None
    i, depth, start = m.end(), 1, m.end()
    while i < len(text) and depth:
        if text[i] == "(":
            depth += 1
        elif text[i] == ")":
            depth -= 1
        i += 1
    args = text[start : i - 1]
    m = re.search(r'(?:value|path)\s*=\s*"([^"]*)"', args)
    if m:
        return m.group(1)
    m = re.search(r'"([^"]*)"', args)
    return m.group(1) if m else None


def controller_path(cls: JavaClass) -> str:
    return mapping_value(cls.annotations, "RequestMapping") or ""


def routes(cls: JavaClass) -> list[tuple[JavaMethod, str, str]]:
    items = []
    for m in cls.methods:
        verb = route_verb(m.annotations)
        if verb is None:
            continue
        sub = None
        for kind in ("Post", "Get", "Put", "Delete", "Patch", "Request"):
            sub = mapping_value(m.annotations, f"{kind}Mapping")
            if sub is not None:
                break
        items.append((m, verb, sub or ""))
    return items


def join_path(base: str, sub: str) -> str:
    path = f"{base}/{sub}"
    path = re.sub(r"/{2,}", "/", path)
    return path.rstrip("/") or "/"


def module_label(cls: JavaClass) -> str:
    """模块名取类注释首句（去掉分隔符后的补充说明），不暴露类名。"""
    first = doc_body(cls.doc).split("\n")[0]
    first = re.split(r"[—–|｜:：]", first)[0].strip()
    strip = jl.CONFIG.get("moduleLabelStrip") or None
    if strip:
        first = re.sub(strip, "", first).strip()
    return clean_inline(first) or "通用接口"


def api_name(method: JavaMethod) -> str:
    """文档标题：优先 @apiName，否则取注释首句并去掉 ①②③ 之类的编号。"""
    _, tags = parse_doc(method.doc or "")
    name = (tags.get("apiName") or [""])[0].strip()
    if name:
        return name
    first = doc_body(method.doc).split("\n")[0]
    return re.sub(r"^[①②③④⑤⑥⑦⑧⑨⑩]\s*", "", first).strip()


def api_desc(method: JavaMethod) -> str:
    """接口说明：优先 @apiDesc，否则用方法注释正文。"""
    _, tags = parse_doc(method.doc or "")
    desc = (tags.get("apiDesc") or [""])[0].strip()
    return clean_inline(desc) if desc else clean_inline(doc_body(method.doc))


# --------------------------------------------------------------------------- #
# 响应包装类型：配置优先，未配置时按常见命名自动探测
# --------------------------------------------------------------------------- #
def detect_type(key: str, patterns_key: str, fallback: str) -> str:
    if jl.CONFIG.get(key):
        return str(jl.CONFIG[key])
    patterns = jl.CONFIG.get(patterns_key) or []
    for pattern in patterns:
        for name in sorted(INDEX):
            if re.search(pattern, name):
                return name
    return fallback


# --------------------------------------------------------------------------- #
# 字段表
# --------------------------------------------------------------------------- #
def expand_response_rows(
    prefix: str, type_text: str, depth: int = 0, seen: tuple = (), path: Path | None = None
) -> list:
    name = base_name(type_text)
    cls = resolve_class(type_text, path)
    if cls is None or name in SCALARS or depth >= 3 or name in seen:
        return []
    rows = []
    for f in resolve_fields(type_text, path):
        key = wire_name(f)
        rows.append((prefix + key, display_type(f.type), doc_text(f.doc)))
        element = element_of(f.type)
        if element and is_object(element):
            rows.extend(expand_response_rows(prefix + key + "[].", element, depth + 1, seen + (name,), cls.path))
        elif is_object(f.type):
            rows.extend(expand_response_rows(prefix + key + ".", f.type, depth + 1, seen + (name,), cls.path))
    return rows


def response_rows(return_type: str) -> list:
    inner = arg_of(return_type, RESPONSE_TYPE) or return_type
    if base_name(inner) == "Void":
        return [("data", "null", "无业务数据，恒为 null")]
    page = arg_of(inner, PAGE_TYPE)
    if page is not None:
        rows = [(f"data.{PAGE_LIST_FIELD}[]", display_type(page) + "[]", "数据列表")]
        rows += expand_response_rows(f"data.{PAGE_LIST_FIELD}[].", page)
        for f in resolve_fields(inner):
            if f.name != PAGE_LIST_FIELD:
                rows.append((f"data.{wire_name(f)}", display_type(f.type), doc_text(f.doc)))
        return rows
    element = element_of(inner)
    if element is not None:
        rows = [("data[]", display_type(element), "数据列表")]
        rows += expand_response_rows("data[].", element)
        return rows
    cls = resolve_class(inner)
    rows = [("data", display_type(inner), "业务数据，字段结构见下表" if cls else "待确认")]
    rows += expand_response_rows("data.", inner)
    return rows


def dataset_field_rows(dataset: dict) -> list:
    """数据集字段表：优先用配置里显式的 fields，其次按 model 指定的源码类型展开。"""
    rows: list = []
    if dataset.get("fields"):
        for field in dataset["fields"]:
            if isinstance(field, (list, tuple)):
                rows.append((field[0], field[1] if len(field) > 1 else "",
                             field[2] if len(field) > 2 else ""))
            else:
                rows.append((field.get("name", ""), field.get("type", ""), field.get("desc", "")))
        return rows
    model = dataset.get("model")
    if not model:
        return rows
    for f in resolve_fields(model):
        key = wire_name(f)
        rows.append((key, display_type(f.type), doc_text(f.doc)))
        element = element_of(f.type)
        if element and is_object(element):
            rows.extend(expand_response_rows(f"{key}[].", element))
        elif is_object(f.type):
            rows.extend(expand_response_rows(f"{key}.", f.type))
    return rows


def request_rows(method: JavaMethod) -> list:
    _, tags = parse_doc(method.doc or "")
    param_docs = {v.split()[0]: " ".join(v.split()[1:]) for v in tags.get("param", []) if v.split()}
    rows = []
    for p in method.params:
        if "@RequestBody" in (p.annotations or ""):
            cls = resolve_class(p.type)
            if cls is None:
                rows.append(("body", display_type(p.type), "是", "待确认"))
                continue
            for f in all_fields(cls):
                rows.append(
                    (
                        wire_name(f),
                        display_type(f.type),
                        "是" if required(f) else "否",
                        enrich(f.default, doc_text(f.doc)),
                    )
                )
            continue
        name = mapping_value(p.annotations, "RequestParam") or p.name
        is_required = not re.search(r"required\s*=\s*false", p.annotations or "")
        rows.append((name, display_type(p.type), "是" if is_required else "否", clean_inline(param_docs.get(p.name, ""))))
    return rows


# --------------------------------------------------------------------------- #
# 示例
# --------------------------------------------------------------------------- #
def pattern_sample(annotations: str) -> str | None:
    """从 @Pattern 的枚举式正则（^(a|b|c)$）取第一个合法值，作为示例值。"""
    m = re.search(r'@Pattern\([^)]*?regexp\s*=\s*"([^"]+)"', annotations or "", re.S)
    if not m:
        return None
    inner = re.search(r"\(([^()]*)\)", m.group(1))
    if not inner:
        return None
    values = [v for v in inner.group(1).split("|") if re.fullmatch(r"[A-Za-z0-9_]+", v)]
    return values[0] if values else None


def api_model_enum(annotations: str) -> str | None:
    """从 @ApiModelProperty 的描述里识别 "a | b | c" 这种枚举写法。"""
    m = re.search(r'@ApiModelProperty\(\s*(?:value\s*=\s*)?"([^"]*)"', annotations or "", re.S)
    if not m:
        return None
    parts = [p.strip() for p in re.split(r"\s*\|\s*|\s+/\s+", m.group(1)) if p.strip()]
    if len(parts) < 2:
        return None
    first = re.search(r"[A-Za-z_][A-Za-z0-9_]*", parts[0])
    return first.group(0) if first else None


def sample_value(type_text: str, name: str = "", doc: str = "") -> object:
    name_l = name.lower()
    if name_l in NAME_SAMPLES:
        return NAME_SAMPLES[name_l]
    if display_type(type_text) == "String":
        text = doc or ""
        if "yyyy-MM-dd HH:mm:ss" in text:
            return f"{SAMPLE_YEAR}-01-01 00:00:00"
        if "yyyy-MM-dd" in text:
            return f"{SAMPLE_YEAR}-01-01"
        if "yyyy-MM" in text:
            return f"{SAMPLE_YEAR}-01"
        if re.search(r"\byyyy\b", text):
            return SAMPLE_YEAR
        if "time" in name_l:
            return f"{SAMPLE_YEAR}-01-01 00:00:00"
        if name_l.endswith("id"):
            return "1"
        return "string"
    name = base_name(type_text)
    if name in ("Integer", "Long", "Short", "int", "long", "short"):
        return 1 if name_l.endswith(("id", "ids")) else 0
    if name in ("Double", "Float", "BigDecimal", "double", "float"):
        return 0.0
    if name in ("Boolean", "boolean"):
        return False
    if name in TIME_TYPES:
        return f"{SAMPLE_YEAR}-01-01 00:00:00"
    if name == "LocalDate":
        return f"{SAMPLE_YEAR}-01-01"
    return None


def sample_object(type_text: str, depth: int = 0, seen: tuple = (), path: Path | None = None) -> object:
    element = element_of(type_text)
    if element is not None:
        return [sample_object(element, depth + 1, seen, path)] if is_object(element) else []
    name = base_name(type_text)
    if arg_of(type_text, "Map"):
        return {}
    cls = resolve_class(type_text, path)
    if cls is None or name in SCALARS or depth >= 3 or name in seen:
        return sample_value(type_text)
    obj: dict = {}
    for f in resolve_fields(type_text, path):
        key = wire_name(f)
        doc = doc_text(f.doc)
        enum_value = pattern_sample(f.annotations) or api_model_enum(f.annotations)
        if display_type(f.type) != "String":
            enum_value = None
        inner = element_of(f.type)
        if f.name in SPECIAL_SAMPLES:
            obj[key] = SPECIAL_SAMPLES[f.name]
        elif key in SPECIAL_SAMPLES:
            obj[key] = SPECIAL_SAMPLES[key]
        elif arg_of(f.type, "Map"):
            obj[key] = {}
        elif enum_value:
            obj[key] = enum_value
        elif inner is not None:
            item = sample_object(inner, depth + 1, seen + (name,), cls.path)
            obj[key] = [item] if item is not None else []
        elif is_object(f.type):
            obj[key] = sample_object(f.type, depth + 1, seen + (name,), cls.path)
        elif f.default and re.fullmatch(r"-?\d+|true|false", f.default.strip()):
            obj[key] = json.loads(f.default.strip())
        else:
            obj[key] = sample_value(f.type, f.name, doc)
    return obj


def response_sample(return_type: str) -> dict:
    """按配置的响应包装类生成示例，不硬编码任何项目字段。"""
    inner = arg_of(return_type, RESPONSE_TYPE) or return_type
    data = None if base_name(inner) == "Void" else sample_object(inner)
    sample = sample_object(RESPONSE_TYPE)
    if not isinstance(sample, dict):
        sample = {}
    sample["data"] = data
    for key, value in ENVELOPE_SAMPLES.items():
        if key in sample:
            sample[key] = value
    for key, value in (("code", 0), ("message", "success"),
                       ("timeStamp", f"{SAMPLE_YEAR}-01-01 10:00:00.000")):
        if key in sample and key not in ENVELOPE_SAMPLES:
            sample[key] = value
    return sample


def request_sample(method: JavaMethod) -> dict | None:
    for p in method.params:
        if "@RequestBody" not in (p.annotations or ""):
            continue
        cls = resolve(base_name(p.type), INDEX, None)
        if cls is None:
            return None
        # 只展示必填字段与带默认值的字段，避免把互斥的可选条件同时列进示例
        full = sample_object(p.type)
        return {
            wire_name(f): full.get(wire_name(f))
            for f in all_fields(cls)
            if required(f) or f.default
        }
    return None


def pretty(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2)


# --------------------------------------------------------------------------- #
# 错误码
# --------------------------------------------------------------------------- #
def error_codes() -> list[tuple[str, str]]:
    """从配置的错误码枚举类提取错误码，按码段前缀过滤。"""
    if not ERROR_CODE_PATTERN:
        return []
    pattern = re.compile(ERROR_CODE_PATTERN, re.M)
    pairs: list[tuple[str, str]] = []
    for path, text in RAW:
        if path.name not in ERROR_CODE_FILES:
            continue
        pairs.extend((code, msg) for code, msg in pattern.findall(text))
    if ERROR_CODE_PREFIXES:
        pairs = [(c, m) for c, m in pairs if c.startswith(ERROR_CODE_PREFIXES)]
    # 去重并保持出现顺序
    seen: set[tuple[str, str]] = set()
    unique = []
    for pair in pairs:
        if pair not in seen:
            seen.add(pair)
            unique.append(pair)
    return unique


# --------------------------------------------------------------------------- #
# Markdown
# --------------------------------------------------------------------------- #
def code_ranges(codes: list) -> str:
    """[3,4,5,6,8,9] -> "3~6、8~9"；非数字主题标识（如数据集名）用顿号原样连接。"""
    if not codes:
        return ""
    if any(not isinstance(code, int) for code in codes):
        return "、".join(f"`{code}`" for code in codes)
    parts: list[str] = []
    start = prev = codes[0]
    for code in codes[1:] + [None]:
        if code is not None and code == prev + 1:
            prev = code
            continue
        parts.append(f"{start}~{prev}" if prev > start else str(start))
        if code is not None:
            start = prev = code
    return "、".join(parts)


def table(headers: list[str], rows: list[tuple]) -> list[str]:
    out = ["| " + " | ".join(headers) + " |", "| " + " | ".join(["---"] * len(headers)) + " |"]
    for row in rows:
        out.append("| " + " | ".join(cell(v) if v not in (None, "") else "-" for v in row) + " |")
    return out


def version() -> str:
    fixed = jl.CONFIG.get("version")
    if fixed:
        return str(fixed)
    try:
        tag = subprocess.run(
            ["git", "describe", "--tags", "--abbrev=0"],
            cwd=jl.ROOT,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        return tag or "v1.0.0"
    except Exception:
        return "v1.0.0"


def auth_header() -> str:
    return str(AUTH.get("header") or "Authorization")


def auth_hint() -> str:
    return str(AUTH.get("valueHint") or "<您的凭据>")


CN_DIGITS = "零一二三四五六七八九"


def cn_number(n: int) -> str:
    """序号转中文数字：1 -> 一，10 -> 十，11 -> 十一，21 -> 二十一。"""
    if n <= 10:
        return "十" if n == 10 else CN_DIGITS[n]
    if n < 20:
        return "十" + CN_DIGITS[n - 10]
    tens, ones = divmod(n, 10)
    return CN_DIGITS[tens] + "十" + (CN_DIGITS[ones] if ones else "")


def md_lines(items) -> list[str]:
    """配置里的 Markdown 片段（字符串或字符串数组）统一转成行列表。"""
    if isinstance(items, str):
        items = [items]
    out: list[str] = []
    for item in items or []:
        if isinstance(item, str):
            out.extend(item.splitlines() or [""])
        elif isinstance(item, (list, tuple)):
            for part in item:
                out.extend(str(part).splitlines())
        else:
            out.append(str(item))
    return out


def apply_blocks(lines: list[str]) -> list[str]:
    """按配置 blocks 覆盖指定小节的正文。

    key 为小节标题（去掉「1.1 」「七、」这类编号前缀后的文字，如 `适用范围`、
    `错误码`、`能力探测`）。命中时用配置里的 Markdown 行替换该标题下的全部内容，
    直到下一个同级或更高级标题；子标题一并被替换。未命中保持默认生成的正文。
    """
    blocks = jl.CONFIG.get("blocks") or {}
    if not blocks:
        return lines
    out: list[str] = []
    i, n = 0, len(lines)
    heading = re.compile(r"^(#{2,4})\s+(.+)$")
    while i < n:
        line = lines[i]
        m = heading.match(line)
        if not m:
            out.append(line)
            i += 1
            continue
        level, text = len(m.group(1)), m.group(2).strip()
        title = re.sub(r"^(?:[0-9]+(?:\.[0-9]+)*|[一二三四五六七八九十]+、)\s*", "", text)
        out.append(line)
        i += 1
        if text in blocks or title in blocks:
            out.append("")
            out.extend(md_lines(blocks[text] if text in blocks else blocks[title]))
            out.append("")
            while i < n:
                nxt = heading.match(lines[i])
                if nxt and len(nxt.group(1)) <= level:
                    break
                i += 1
    return out


def build(out_path: Path) -> None:
    global INDEX, RAW, RESPONSE_TYPE, PAGE_TYPE
    INDEX, RAW = index_project()

    controllers = collect_controllers(INDEX, jl.CONFIG.get("controllerIncludes"))
    # 响应包装类依赖索引，必须在索引建立后再解析
    RESPONSE_TYPE = detect_type("responseType", "responseTypePatterns", "Result")
    PAGE_TYPE = detect_type("pageType", "pageTypePatterns", "PageResult")

    controllers.sort(
        key=lambda c: (
            CONTROLLER_ORDER.index(c.name) if c.name in CONTROLLER_ORDER else len(CONTROLLER_ORDER),
            c.name,
        )
    )

    sections: list[tuple[JavaClass, JavaMethod, str, str]] = []
    for cls in controllers:
        base = controller_path(cls)
        for method, verb, sub in routes(cls):
            if not in_scope(scope_of(method)):
                continue
            sections.append((cls, method, verb, join_path(base, sub)))

    lines: list[str] = []
    add = lines.append

    # 章节编号随可选章节有无而变化：先决定顺序，再按顺序取中文序号。
    chapter_names = ["文档说明", "接入说明", "统一响应结构", "接口总览", "接口详情", "推送与回调",
                     "错误码", "调用示例"]
    if CHECKLIST:
        chapter_names.append("联调清单")
    if FAQ:
        chapter_names.append("常见问题")
    chapter_names.append("接口速查表")
    ch = {name: f"{cn_number(i + 1)}、{name}" for i, name in enumerate(chapter_names)}

    add(f"# {TITLE}")
    add("")
    add(f"> 文档版本：{version()}　｜　生成日期：{date.today().isoformat()}　｜　来源：源码 Javadoc 自动生成")
    if jl.CONFIG.get("intro"):
        add(f"> {jl.CONFIG['intro']}")
    add("")
    add("## 目录")
    add("")
    toc_start = len(lines)

    # 一、文档说明
    add(f"## {ch['文档说明']}")
    add("")
    add("### 1.1 适用范围")
    add("")
    add("本文档收录以下接口：")
    add("")
    for cls in controllers:
        add(f"- `{controller_path(cls) or '/'}`：{module_label(cls)}")
    add("")
    add("### 1.2 内容边界")
    add("")
    add(f"- 仅收录{jl.CONFIG.get('scopeDesc', '面向全部客户')}的接口，其余接口不在本文档范围内。")
    if PUSH_TOPICS:
        add(f"- 推送数据结构覆盖订阅主题 {code_ranges([t[0] for t in PUSH_TOPICS])}；未列出的主题不在本文档范围内。")
    for note in jl.CONFIG.get("boundaryNotes") or []:
        add(f"- {note}")
    add("- 字段含义见各接口的字段说明；未在文档中注明的取值格式，以平台实际返回为准。")
    add("")
    add("### 1.3 阅读约定")
    add("")
    add("| 列名 | 含义 |")
    add("|---|---|")
    add("| 必填 | 「是」表示请求中必须携带；「否」表示可选，未传时按接口默认行为处理 |")
    add("| 类型 | JSON 数据类型：`Integer` / `Long` 为整数，`String` 为字符串，`Boolean` 为布尔值；`Object` / `Object[]` 为结构体及其数组，字段在下方按点号路径展开 |")
    add("| 默认值 | 字段注释中标注 `（默认 x）` 的为未传时的取值 |")
    add("| 空值 | 查询响应中值为 `null` 的字段原样返回；推送报文中值为 `null` 的字段不出现 |")
    add("")
    if ORGANIZATION or jl.CONFIG.get("organizationNote"):
        add("### 1.4 接口组织方式")
        add("")
        if jl.CONFIG.get("organizationNote"):
            add(str(jl.CONFIG["organizationNote"]))
            add("")
        if ORGANIZATION:
            rows = [tuple(row) if isinstance(row, (list, tuple)) else
                    (row.get("form", ""), row.get("api", ""), row.get("datasets", ""), row.get("note", ""))
                    for row in ORGANIZATION]
            add("\n".join(table(["形态", "接口", "数据集参数", "说明"], rows)))
            add("")
        if jl.CONFIG.get("organizationTail"):
            add(str(jl.CONFIG["organizationTail"]))
            add("")

    # 二、接入说明
    add(f"## {ch['接入说明']}")
    add("")
    add("### 2.1 接入地址")
    add("")
    if API_PREFIX:
        add(f"所有接口统一前缀 `{API_PREFIX}`，请求方法与完整路径见「{ch['接口总览']}」。")
    else:
        add(f"请求方法与完整路径见「{ch['接口总览']}」。")
    add("")
    add("### 2.2 认证方式")
    add("")
    add(AUTH.get("intro") or "所有接口需要在请求头中携带认证信息：")
    add("")
    add("```http")
    add(f"{auth_header()}: {auth_hint()}")
    add("```")
    add("")
    if AUTH.get("note"):
        add(AUTH["note"])
        add("")
    if AUTH.get("headers"):
        header_rows = [tuple(row) if isinstance(row, (list, tuple)) else
                       (row.get("name", ""), row.get("required", ""), row.get("desc", ""))
                       for row in AUTH["headers"]]
        add("\n".join(table(["请求头", "必填", "说明"], header_rows)))
        add("")
    if AUTH.get("signature"):
        sig_rows = [tuple(row) if isinstance(row, (list, tuple)) else
                    (row.get("item", ""), row.get("value", ""))
                    for row in AUTH["signature"]]
        add("\n".join(table(["项", "约定"], sig_rows)))
        add("")
    if AUTH.get("signatureNote"):
        add("\n".join(md_lines(AUTH["signatureNote"])))
        add("")
    add("### 2.3 请求约定")
    add("")
    add("| 项目 | 约定 |")
    add("|---|---|")
    add(f"| 请求方法 | 以「{ch['接口总览']}」为准；除个别接口使用 URL 查询参数外，参数均通过请求体传递 |")
    add("| 请求体 | JSON，`Content-Type: application/json` |")
    add("| 编码 | UTF-8 |")
    if PAGE_PARAMS:
        page_desc = "`  / `".join(PAGE_PARAMS)
        add(f"| 翻页 | `{page_desc}`，页码从 {PAGE_START} 开始 |")
    add("")
    add("### 2.4 权限范围")
    add("")
    add("接口仅返回当前凭据对应用户权限范围内的数据；越权访问返回业务错误。")
    add("")

    # 三、统一响应
    add(f"## {ch['统一响应结构']}")
    add("")
    add("### 3.1 响应包体")
    add("")
    env_rows = [(f.name, display_type(f.type), doc_text(f.doc)) for f in resolve_fields(RESPONSE_TYPE)]
    if env_rows:
        add("\n".join(table(["字段", "类型", "说明"], env_rows)))
        add("")
        add("成功响应的状态码为约定成功值；失败时返回非成功码，`data` 为 `null`，错误描述见消息字段。")
    else:
        add(f"> 未在源码中解析到响应包装类 `{RESPONSE_TYPE}`，请在 api-doc.config.json 中配置 `responseType`。")
    add("")
    add("### 3.2 分页结构")
    add("")
    page_rows = [(f.name, display_type(f.type), doc_text(f.doc)) for f in resolve_fields(PAGE_TYPE)]
    if page_rows:
        add(f"分页接口的 `data` 为以下结构（列表字段 `{PAGE_LIST_FIELD}`）：")
        add("")
        add("\n".join(table(["字段", "类型", "说明"], page_rows)))
    else:
        add(f"> 未解析到分页包装类 `{PAGE_TYPE}`；如无分页接口可忽略，否则请在 api-doc.config.json 中配置 `pageType`。")
    add("")

    # 四、接口总览
    add(f"## {ch['接口总览']}")
    add("")
    add("\n".join(
        table(
            ["序号", "接口", "方法", "路径"],
            [(str(i), api_name(m), verb, path) for i, (_, m, verb, path) in enumerate(sections, 1)],
        )
    ))
    add("")

    # 五、接口详情
    add(f"## {ch['接口详情']}")
    add("")
    for i, (cls, method, verb, path) in enumerate(sections, 1):
        add(f"### 5.{i} {api_name(method)}")
        add("")
        add(f"**请求地址**：`{verb} {path}`")
        add("")
        add(f"**接口说明**：{api_desc(method)}")
        add("")
        req = request_rows(method)
        add("**请求参数**" + ("（无）" if not req else ""))
        add("")
        if req:
            add("\n".join(table(["字段", "类型", "必填", "说明"], req)))
            add("")
        resp = response_rows(method.return_type)
        add("**响应字段**（`data` 内结构）")
        add("")
        add("\n".join(table(["字段", "类型", "说明"], resp)))
        add("")
        sample_req = request_sample(method)
        if sample_req is not None:
            add("**请求示例**")
            add("")
            add("```json")
            add(pretty(sample_req))
            add("```")
            add("")
        add("**响应示例**")
        add("")
        add("```json")
        add(pretty(response_sample(method.return_type)))
        add("```")
        add("")

    # 5.x 数据集与字段字典（可选：配置 datasets 才有）
    if DATASETS:
        dict_idx = len(sections) + 1
        add(f"### 5.{dict_idx} 数据集与字段字典")
        add("")
        sub = 1
        resource = [d for d in DATASETS if (d.get("kind") or "resource") == "resource"]
        metrics = [d for d in DATASETS if (d.get("kind") or "resource") == "metric"]
        add(f"#### 5.{dict_idx}.{sub} 数据集清单")
        add("")
        if resource:
            add("**资源型数据集**，走资源型全量与增量接口：")
            add("")
            add("\n".join(table(
                ["标识", "名称", "说明"],
                [(f"`{d['id']}`", d.get("name", ""), d.get("desc", "")) for d in resource],
            )))
            add("")
        if metrics:
            add("**指标型主题**，不写入变更流、无变更序号：")
            add("")
            add("\n".join(table(
                ["标识", "名称", "形态", "是否支持拉取", "是否支持订阅推送"],
                [(f"`{d['id']}`", d.get("name", ""), d.get("form", ""),
                  d.get("pull", ""), d.get("push", "")) for d in metrics],
            )))
            add("")
        sub += 1
        if IDENTIFIERS:
            add(f"#### 5.{dict_idx}.{sub} 标识约定")
            add("")
            id_rows = [tuple(r) if isinstance(r, (list, tuple)) else
                       (r.get("name", ""), r.get("desc", "")) for r in IDENTIFIERS]
            add("\n".join(table(["标识", "稳定性与用途"], id_rows)))
            add("")
            sub += 1
        for d in DATASETS:
            field_rows = dataset_field_rows(d)
            if not field_rows and not d.get("semanticNotes"):
                # 指标型数据集只进 5.x.1 清单，不再单独占一节
                continue
            add(f"#### 5.{dict_idx}.{sub} `{d['id']}` {d.get('name', '')}".rstrip())
            add("")
            if d.get("intro"):
                add(str(d["intro"]))
                add("")
            if field_rows:
                add("\n".join(table(["字段", "类型", "说明"], field_rows)))
                add("")
            if d.get("semanticNotes"):
                add("**字段语义注意**：")
                add("")
                add("\n".join(table(
                    ["字段", "易误解为", "实际含义"],
                    [tuple(row) for row in d["semanticNotes"]],
                )))
                add("")
            sub += 1

    # 六、推送与回调
    add(f"## {ch['推送与回调']}")
    add("")
    if not PUSH_TOPICS:
        add("本文档不涉及消息推送。")
        add("")
    else:
        sub = 1
        intro = jl.CONFIG.get("pushIntro")
        if intro is None:
            intro = "订阅成功后，平台通过 HTTP POST 向登记的回调地址推送消息，报文格式为 `{\"payload\": {...}}`。"
        if intro:
            add(str(intro))
            add("")
        add(f"### 6.{sub} 主题清单")
        add("")
        sub += 1
        if len(PUSH_TOPICS[0]) >= 8:
            # 扩展形态：(code, 名称, 说明, payload 类名, 报文形态, 触发时机, 单报文上限, 幂等键)
            rows = [(t[0], t[1], t[4], t[5], t[6], t[7]) for t in PUSH_TOPICS]
            add("\n".join(table(
                ["标识", "名称", "报文形态", "触发时机", "单报文上限", "幂等键"], rows)))
        else:
            add("\n".join(table(["code", "主题", "说明"], [(c, n, d) for c, n, d, _ in PUSH_TOPICS])))
        add("")
        if PUSH_RULES:
            add(f"### 6.{sub} 订阅与投递规则")
            add("")
            add("\n".join(md_lines(PUSH_RULES)))
            add("")
            sub += 1
        for section in PUSH_MESSAGE_SECTIONS:
            title = section.get("title", "") if isinstance(section, dict) else ""
            body = section.get("lines", []) if isinstance(section, dict) else section
            add(f"### 6.{sub} {title}".rstrip())
            add("")
            add("\n".join(md_lines(body)))
            add("")
            sub += 1
        # 结构相同的主题合并说明，避免重复表格
        groups: list[tuple[str, list]] = []
        for topic in PUSH_TOPICS:
            if groups and groups[-1][0] == topic[3]:
                groups[-1][1].append(topic)
            else:
                groups.append((topic[3], [topic]))
        for cls_name, topics in groups:
            if not cls_name:
                # 主题未登记 payload 类型（报文在 6.x 报文说明中用文字描述）：不生成字段表与示例
                continue
            codes = [t[0] for t in topics]
            span = f"主题 {codes[0]}" if len(codes) == 1 else f"主题 {codes[0]}~{codes[-1]}"
            add(f"### 6.{sub} {span} — {'、'.join(t[1] for t in topics)}")
            add("")
            sub += 1
            for topic in topics:
                add(f"- 主题 {topic[0]}（{topic[1]}）：{topic[2]}。")
            add("")
            type_field = jl.CONFIG.get("pushTypeField") or "typeName"
            if len({t[3] for t in topics}) == 1 and len(topics) > 1:
                add(f"上述主题的 payload 结构一致，仅 `{type_field}` 与数据时间不同。")
                add("")
            rows = []
            for f in resolve_fields(cls_name):
                key = wire_name(f)
                rows.append((f"payload.{key}", display_type(f.type), doc_text(f.doc)))
                element = element_of(f.type)
                if element and is_object(element):
                    rows.extend(expand_response_rows(f"payload.{key}[].", element))
            add("\n".join(table(["字段", "类型", "说明"], rows)))
            add("")
            payload = sample_object(cls_name)
            if isinstance(payload, dict) and type_field in payload:
                payload[type_field] = topics[0][1]
            add("```json")
            add(pretty({"payload": payload}))
            add("```")
            add("")
        if PUSH_VERIFY:
            add(f"### 6.{sub} 回调验签")
            add("")
            add("\n".join(md_lines(PUSH_VERIFY)))
            add("")


    # 七、错误码
    add(f"## {ch['错误码']}")
    add("")
    if jl.CONFIG.get("errorCodeNote"):
        add(jl.CONFIG["errorCodeNote"])
        add("")
    add("| 错误码 | 说明 |")
    add("|---|---|")
    codes = sorted(error_codes(), key=lambda x: x[0])
    for code, msg in codes:
        add(f"| `{code}` | {msg} |")
    if not codes:
        add("| - | 暂无错误码定义 |")
    add("")
    if RETRY_POLICY:
        add("### 7.1 重试策略")
        add("")
        retry_rows = [tuple(r) if isinstance(r, (list, tuple)) else
                      (r.get("scene", ""), r.get("policy", "")) for r in RETRY_POLICY]
        add("\n".join(table(["场景", "约定"], retry_rows)))
        add("")

    # 八、调用示例
    add(f"## {ch['调用示例']}")
    add("")
    seen_controllers: set[str] = set()
    for cls, method, verb, path in sections:
        if cls.name in seen_controllers or request_sample(method) is None:
            continue
        seen_controllers.add(cls.name)
        add(f"**{api_name(method)}**")
        add("")
        add("```bash")
        add(f"curl -X {verb} \"http://<host>{path}\" \\")
        add(f'  -H "{auth_header()}: {auth_hint()}" \\')
        add('  -H "Content-Type: application/json" \\')
        add(f"  -d '{json.dumps(request_sample(method), ensure_ascii=False)}'")
        add("```")
        add("")

    # 联调清单 / 常见问题（可选）
    if CHECKLIST:
        add(f"## {ch['联调清单']}")
        add("")
        if jl.CONFIG.get("checklistIntro"):
            add("\n".join(md_lines(jl.CONFIG["checklistIntro"])))
            add("")
        checklist_no = str(chapter_names.index("联调清单") + 1)
        for i, group in enumerate(CHECKLIST, 1):
            add(f"### {checklist_no}.{i} {group.get('title', '')}".rstrip())
            add("")
            if group.get("intro"):
                add(str(group["intro"]))
                add("")
            add("\n".join(table(
                ["#", "场景", "预期"],
                [tuple(row) for row in group.get("rows", [])],
            )))
            add("")
    if FAQ:
        add(f"## {ch['常见问题']}")
        add("")
        for item in FAQ:
            if isinstance(item, dict):
                q, a = item.get("q", ""), item.get("a", "")
            else:
                q, a = item[0], item[1]
            add(f"**问：{q}**")
            add("")
            add(str(a))
            add("")

    # 速查表
    add(f"## {ch['接口速查表']}")
    add("")
    add("\n".join(table(["序号", "接口", "方法", "路径"], [
        (str(i), api_name(m), verb, path) for i, (_, m, verb, path) in enumerate(sections, 1)
    ])))
    add("")

    toc: list[str] = []
    depth = int(jl.CONFIG.get("tocDepth") or 1)
    for line in lines:
        m = re.match(r"^(#{2,3})\s+(.+)$", line)
        if not m or m.group(2).strip() == "目录":
            continue
        if len(m.group(1)) == 3 and depth < 2:
            continue
        title = m.group(2).strip()
        anchor = re.sub(r"[^\w\u4e00-\u9fff -]", "", title).strip().replace(" ", "-").lower()
        indent = "" if len(m.group(1)) == 2 else "  "
        toc.append(f"{indent}- [{title}](#{anchor})")
    lines[toc_start:toc_start] = toc + [""]
    content = "\n".join(apply_blocks(lines))
    verify(content, len(sections))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(content, encoding="utf-8")
    try:
        shown = out_path.relative_to(jl.ROOT)
    except ValueError:
        shown = out_path
    print(f"已生成 {shown}：{len(sections)} 个接口，{len(PUSH_TOPICS)} 个推送主题")


def verify(content: str, expected: int) -> None:
    """最小自检：接口数、必备块、无空值、无内部标识。"""
    assert expected > 0, ("未解析到任何接口：请检查 api-doc.config.json 的 "
                          "src/srcRoots/scope 与方法 Javadoc 上的 @apiScope")
    if not jl.CONFIG.get("blocks"):
        # 配置了 blocks 时，接口正文可能整段来自配置，不再按默认生成块计数
        assert content.count("**请求地址**") == expected, "接口详情数量与路由数量不一致"
        assert content.count("**响应字段**") == expected, "存在缺少响应字段表的接口"
    if not jl.CONFIG.get("blocks"):
        assert not re.search(r"\b(None|nan|NaN)\b", content), "文档中存在 Python 空值"
        assert len(re.findall(r"^\|(?:\s*-+\s*\|)+$", content, re.M)) >= expected, "存在缺少表格的接口"
    if DATASETS:
        assert "数据集与字段字典" in content, "配置了 datasets 但未生成数据集与字段字典"
    leaks = sorted(set(INTERNAL_MARKERS.findall(content)))
    assert not leaks, f"文档中出现内部标识：{leaks}（可在 api-doc.config.json 的 internalMarkers 中调整）"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="由 Javadoc 生成 Markdown 接口文档")
    parser.add_argument("--out", default=None, help="输出文件路径（默认取配置 output）")
    parser.add_argument("--root", default=None, help="仓库根目录（默认自动向上查找）")
    parser.add_argument("--config", default=None, help="配置文件路径（默认 <root>/api-doc.config.json）")
    parser.add_argument("--scope", default=None, help="覆盖配置中的 scope")
    args = parser.parse_args(argv)
    jl.init(args.root, args.config, args.scope)
    reload_config()
    out = Path(args.out) if args.out else jl.ROOT / jl.CONFIG.get("output", "docs/api-doc.md")
    build(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
