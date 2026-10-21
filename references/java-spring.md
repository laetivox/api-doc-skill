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
| `auth` | `header` / `intro` / `valueHint` / `note`，控制认证章节与示例报文头 |
| `extraTypes` / `pushTopics` / `pushTypeField` | 推送结构检查范围、文档章节（`[code, 名称, 说明, payload类名]`）、主题字段名 |
| `specialSamples` / `nameSamples` / `sampleYear` / `envelopeSamples` | 固定示例值（按字段名/小写字段名）、示例年份、外层包装示例覆盖 |
| `errorCodeFiles` / `errorCodePattern` / `errorCodePrefixes` / `errorCodeNote` | 错误码来源文件、提取正则、收录码段、章节说明 |
| `scopeDesc` / `boundaryNotes` | 范围描述句、"内容边界"补充条目 |
| `internalMarkers` / `internalRemarkTags` / `moduleLabelStrip` | 泄露黑名单正则、需从客户文案中剔除的备注前缀、模块名前缀剥离正则 |

换项目必须填：`title`、`src`/`srcRoots`、`scope`、`responseType`、`pageType`、`auth`。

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
