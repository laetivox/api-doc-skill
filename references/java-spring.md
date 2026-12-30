# Java / Spring 加速器

本文件只针对 Spring MVC / Spring Boot 的 Java 源码。契约与输出标准仍以 `doc-contract.md`、`doc-structure.md` 为准，脚本只是把"清点 + 生成"两步自动化。

## 1. 安装与运行

```bash
# 1) 把两个脚本拷进目标仓库
#    目标仓库/
#      api-doc.config.json      <- 从 assets/api-doc.config.json 复制后填写
#      scripts/javadoc_lint.py
#      scripts/gen_api_doc.py

# 2) 在仓库根目录执行（Windows 用 python，macOS/Linux 可用 python3）
python scripts/javadoc_lint.py
python scripts/gen_api_doc.py            # 输出路径取配置中的 output

# 常用参数
python scripts/javadoc_lint.py --root . --config api-doc.config.json --scope customer
python scripts/gen_api_doc.py --out docs/api-doc.md
```

- 依赖：Python 3.9+，只用标准库，不需要 `pip install`。
- 没有配置文件也能跑（使用内置默认值），但换项目时几乎一定需要配置。
- `javadoc_lint.py` 有错误时退出码为 1，可直接作为 CI 门禁；`gen_api_doc.py` 写文件前会自检，失败即抛错、不产出文件。

## 2. 识别规则

| 项目 | 规则 |
|---|---|
| 控制器 | 类上有 `@RestController` 或 `@Controller`；无注解时可用 `controllerIncludes` 按路径关键字兜底 |
| 路由 | `@GetMapping` / `@PostMapping` / `@PutMapping` / `@DeleteMapping` / `@PatchMapping`；方法级 `@RequestMapping` 按 `method = RequestMethod.X` 取动词，未声明时用 `defaultVerb` |
| 路径 | 类级 `@RequestMapping` 前缀 + 方法级路径，多余斜杠自动合并 |
| 范围 | 方法 Javadoc 中的 `@apiScope` 命中配置值 |
| 字段 | 请求/响应模型按字段递归展开（只跟字段类型，不跟方法），嵌套上限 3 层 |
| 推送 | 不在签名上的结构必须登记到 `extraTypes`，才会被检查与输出 |

## 3. 配置参考

完整键与默认值见 `assets/api-doc.config.json`。按用途分组：

| 键 | 说明 |
|---|---|
| `src` / `srcRoots` | 源码根目录。`srcRoots` 优先；`src` 不存在时自动扫描 `*/src/main/java`（多模块） |
| `controllerIncludes` | 仅用于兜底识别无注解的控制器（路径关键字） |
| `scope` / `scopes` | 本次收录的 `@apiScope` 值 / 合法值集合（默认 `common`、`customer`，`all` 表示全部） |
| `title` / `intro` / `version` / `output` | 文档标题、导语、版本（空则取 git tag）、输出路径 |
| `apiPrefix` / `controllerOrder` | 统一前缀（仅说明文案）、控制器输出顺序 |
| `responseType` / `responseTypePatterns` | 统一响应包装类；空则按命名模式自动探测 |
| `pageType` / `pageTypePatterns` | 分页包装类；空则自动探测 |
| `pageListField` / `pageParams` / `pageStart` / `defaultVerb` | 列表字段名、翻页参数名、起始页码、`@RequestMapping` 缺省动词 |
| `auth` | `header` / `intro` / `valueHint` / `note`，控制认证章节与示例报文头；可选 `headers`（`[[请求头, 必填, 说明], ...]`）、`signature`（`[[项, 约定], ...]`）、`signatureNote`（Markdown 行）补充签名约定 |
| `extraTypes` / `pushTopics` / `pushTypeField` | 推送结构检查范围、文档章节、主题字段名。`pushTopics` 每项为 `[code, 名称, 说明, payload类名]`，或扩展 8 元组 `[code, 名称, 说明, payload类名, 报文形态, 触发时机, 单报文上限, 幂等键]`（扩展形态下 6.1 表格多出后四列） |
| `pushRules` / `pushCallbackVerify` | 6.x 订阅与投递规则、6.x 回调验签：Markdown 行数组，原样输出；不配置则不出这两节 |
| `organization` / `organizationNote` / `organizationTail` | 1.4 接口组织方式：`[[形态, 接口, 数据集参数, 说明], ...]` 与表前/表后说明 |
| `datasets` | 5.x 数据集与字段字典：`[{id, name, desc, kind, fields|model, semanticNotes, ...}]`，见下 |
| `identifiers` | 5.x.2 标识约定：`[[标识, 稳定性与用途], ...]` |
| `retryPolicy` | 7.1 重试策略：`[[场景, 约定], ...]` |
| `checklist` | 联调清单：`[{title, intro, rows: [[编号, 场景, 预期], ...]}, ...]`，每个分组一节 |
| `faq` | 常见问题：`[[问题, 回答], ...]`，输出为「**问：问题**」+ 回答段 |
| `pushMessageSections` | 6.x 报文说明：`[{title, lines}, ...]`；配合 `pushTopics` 的 8 元组（payload 类名为空）使用，替代按类展开的字段表 |
| `pushIntro` | 第六章导语；缺省为「订阅成功后…」的固定句，置空字符串则不输出 |
| `tocDepth` | 目录层级：`1` 只列章（默认），`2` 同时列 `###` 小节 |
| `checklistIntro` | 联调清单章节正文（9.1 之前的导语） |
| `blocks` | 按小节标题覆盖正文（见 3.2），`{"适用范围": ["markdown 行", ...]}` |
| `specialSamples` / `nameSamples` / `sampleYear` / `envelopeSamples` | 固定示例值（按字段名/小写字段名）、示例年份、外层包装示例覆盖 |
| `errorCodeFiles` / `errorCodePattern` / `errorCodePrefixes` / `errorCodeNote` | 错误码来源文件、提取正则、收录码段、章节说明 |
| `scopeDesc` / `boundaryNotes` | 范围描述句、"内容边界"补充条目 |
| `internalMarkers` / `internalRemarkTags` / `moduleLabelStrip` | 泄露黑名单正则、需从客户文案中剔除的备注前缀、模块名前缀剥离正则 |

换项目必须填：`title`、`src`/`srcRoots`、`scope`、`responseType`、`pageType`、`auth`。

### 3.1 数据集与字段字典（`datasets`）

`datasets` 配置后，在接口详情末尾输出「5.x 数据集与字段字典」：先出数据集清单（资源型 / 指标型），再出标识约定（配了 `identifiers` 时），然后每个数据集一节字段表。每个数据集对象：

| 键 | 说明 |
|---|---|
| `id` | 数据集标识，如 `dept`、`hazard_history` |
| `name` | 中文名称 |
| `desc` | 一句话说明（清单表用） |
| `kind` | `resource`（默认）或 `metric`；`metric` 必填 `form` / `pull` / `push` 三列 |
| `fields` | 显式字段表 `[[字段, 类型, 说明], ...]`；适合 Java `record` 等解析不到字段的模型 |
| `model` | 源码类型名，脚本按 Javadoc 展开字段（`fields` 优先于 `model`）；嵌套结构自动按点号路径展开 |
| `intro` | 该数据集字段表之前的说明段落 |
| `semanticNotes` | 字段语义注意表 `[[字段, 易误解为, 实际含义], ...]` |

只有字段表或 `semanticNotes` 的数据集才会单独成节；指标型只在清单表出现。

### 3.2 小节正文覆盖（`blocks`）

需要整段自定义正文时（例如本节内容无法由源码注释推导：适用范围表、签名说明、处理规则、调用示例脚本），
用 `blocks` 覆盖，不必改生成器：

```json
"blocks": {
  "适用范围": ["| 场景 | 是否适用 |", "| --- | --- |", "| 定期同步 | 适用 |"],
  "5.4 指标查询": ["...整段 Markdown 行..."],
  "错误码": ["..."]
}
```

- key 是小节标题去编号后的文字（`适用范围`、`能力探测`、`错误码`）；同名标题（如 API「指标查询」与联调分组「指标查询」）用带编号的完整标题做 key。
- 命中后替换该标题下直到下一个同级/更高级标题的全部内容（子标题一并被替换）；未命中用默认生成的正文。
- 被 `blocks` 覆盖的小节不再参与「接口数 / 响应字段数」等生成块自检；泄漏检查与空值检查保留。

## 4. Javadoc 契约速览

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
@PostMapping("/list")
public ApiResponse<PageResult<OrderVO>> list(@RequestBody @Valid OrderQueryInput input) { ... }
```

字段说明写在声明正上方；`@JsonProperty` / `@JSONField` 决定报文名。完整规则见 `doc-contract.md`。

## 5. 已知局限（不满足时需手工补或改脚本）

- 只解析 Java 源码；Kotlin（KDoc）、JAX-RS、Spring WebFlux 函数式路由不支持。
- 不支持 Java `record`（`record X(...)` 的组件不会被识别为字段）。
- 用正则 + 掩码而非语法树：极端写法（超长泛型、跨行注解实参）可能解析不到。
- 统一响应若由 `ResponseBodyAdvice` 在运行时包装，脚本看不到包装动作，需显式配置 `responseType`。
- Lombok 生成的 getter/setter 不影响解析（字段仍在源码中），但 `@Data` 上的类注释必须有。
- 同名类按 import 路径 → 同文件内部类 → 首个定义解析，跨模块同名类需用 `srcRoots` 或调整配置缩小范围。
