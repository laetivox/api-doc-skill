# api-doc-skill

把后端源码变成**可直接交付给客户的 API 文档**的 skill。skill 名为 `api-doc`，适用于 Java/Spring、Node、Python、Go、.NET、PHP、Ruby 等后端服务。

文档的唯一事实来源是源码注释与代码本身：接口说明、字段含义、必填规则、枚举值与错误码都从代码中取，代码里没有的内容一律写 `待确认`，不臆造业务规则。

## 解决什么问题

- 手写接口文档容易与代码脱节，改完接口忘记改文档。
- 直接把 Swagger/OpenAPI 导出的内容给客户，会暴露类名、包名、框架概念和内部字段。
- 文档格式每次都不一样，客户每次接入都要重新适应。
- 字段说明散落在注解、行尾注释和聊天记录里，无法作为发布依据。

本 skill 把「对外说明」收敛到源码注释这一处，用完整性门禁保证覆盖率，再用固定骨架产出结构稳定的 Markdown。

## 特性

- **技术栈无关的契约**：同一套语义，Java 用 Javadoc，TS 用 JSDoc，Python 用 docstring，Go 用行注释。各语言写法见 `references/doc-contract.md`。
- **三个接口标记**：`@apiScope` 决定归属哪份文档，`@apiName` 是客户看到的标题，`@apiDesc` 是面向客户的说明。
- **字段说明写在声明正上方**：行尾注释、序列化注解里的描述都不算，避免「注解里有、文档里没有」。
- **完整性门禁**：接口、参数、返回值、模型字段逐项清点，0 错误才允许发布。
- **固定的文档骨架**：九章主结构 + 可选的字段字典、推送规则、重试策略、联调清单、常见问题，每个接口固定「地址 / 说明 / 请求参数 / 响应字段 / 示例」四段，便于版本间 diff。
- **泄露检查**：类名、包名、框架名、内部服务名与开发术语不得进入客户文档。
- **Java/Spring 自动化**：自带清点与生成脚本，仅用 Python 标准库，无需安装依赖。

## 目录结构

```text
.
├── SKILL.md                      # skill 入口：何时使用、四步工作流、硬性规则
├── references/
│   ├── doc-contract.md           # 文档契约：标记、字段规则、报文名、示例推导、错误码
│   ├── doc-structure.md          # 输出标准：章节骨架、表格、示例、脱敏、交付检查
│   ├── stack-recipes.md          # 各技术栈如何定位路由、模型、必填与错误码
│   └── java-spring.md            # Java/Spring 加速器：脚本用法与配置参考
├── scripts/
│   ├── javadoc_lint.py           # 契约完整性扫描（可作 CI 门禁）
│   └── gen_api_doc.py            # 从 Javadoc 生成 Markdown 文档
└── assets/
    └── api-doc.config.json       # 配置模板
```

## 快速开始

### 环境

- Python 3.9+，只用标准库。
- 生成阶段需要目标项目的源码。脚本只读取源码文本，不编译、不启动项目、不连接数据库。

### Java / Spring 项目

1. 把脚本和配置模板复制到目标仓库根目录：

   ```bash
   cp scripts/javadoc_lint.py scripts/gen_api_doc.py <目标仓库>/scripts/
   cp assets/api-doc.config.json <目标仓库>/api-doc.config.json
   ```

2. 按项目实际情况修改配置。换项目至少要填 `title`、`src` / `srcRoots`、`scope`、`responseType`、`pageType`、`auth`。

3. 在控制器方法与模型字段上补齐契约注释（写法见下一节）。

4. 运行完整性扫描，修到 0 错误：

   ```bash
   python scripts/javadoc_lint.py --root .
   ```

5. 生成文档：

   ```bash
   python scripts/gen_api_doc.py --root . --out docs/api-doc.md
   ```

   生成器写文件前会自检接口数量、表格完整性、空值占位与内部标识；自检失败会抛错，不产出文件。

6. 按 `references/doc-structure.md` 的交付检查逐项核对，再发布。

### 其他技术栈

脚本只解析 Java 源码，其他栈按下面的方式手工执行同一套流程：

1. 按 `references/stack-recipes.md` 找到路由、请求/响应模型、必填规则、报文名与错误码来源。
2. 按 `references/doc-contract.md` 在源码中建立同样的注释契约。
3. 按该契约逐项清点，修到 0 错误。
4. 按 `references/doc-structure.md` 产出文档，并执行泄露检查。

## 契约速览

### 接口注释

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
public ApiResponse<PageResult<OrderVO>> list(@RequestBody @Valid OrderQueryInput input) {
    // ...
}
```

| 标记 | 含义 | 必填 |
| --- | --- | --- |
| `@apiScope` | 接口归属哪一份文档，如 `common` / `customer` | 是，且只能有一个 |
| `@apiName` | 客户看到的接口标题，用业务语义而非方法名 | 是 |
| `@apiDesc` | 面向客户的接口说明 | 否，缺省用注释正文 |

### 字段注释

说明写在字段声明**正上方**，必填由校验声明推导，不在注释里重复写：

```java
/**
 * 商户ID
 */
@NotNull(message = "商户ID不能为空")
private Integer merchantId;
```

字段名以报文中的名称为准：`@JsonProperty`、`@JSONField`、`@JsonNaming` 等重命名机制会覆盖源码变量名。

## 文档骨架

生成的 Markdown 固定为以下结构，便于不同项目、不同版本之间并排比较：

1. 文档说明：适用范围、内容边界、阅读约定、（可选）接口组织方式
2. 接入说明：接入地址、认证方式（可选请求头表与签名约定）、请求约定、权限范围
3. 统一响应结构：响应包体、分页结构
4. 接口总览
5. 接口详情：每个接口固定四段；末尾（可选）数据集与字段字典
6. 推送与回调：主题清单、（可选）订阅与投递规则、各报文结构、（可选）回调验签
7. 错误码；（可选）重试策略
8. 调用示例
9. （可选）联调清单
10. （可选）常见问题
11. 接口速查表

可选章节由配置驱动：配了对应键才产出，章节序号自动顺延。完整规则见 `references/doc-structure.md`。

## 配置说明

配置放在目标仓库根目录的 `api-doc.config.json`，全部键都有默认值，但换项目时通常需要覆盖。按用途分组：

| 分组 | 键 | 说明 |
| --- | --- | --- |
| 源码 | `src` / `srcRoots` | 源码根目录；多模块项目用 `srcRoots` |
| 范围 | `scope` / `scopes` / `controllerIncludes` | 本次收录的 `@apiScope` 值、合法值集合、无注解控制器的兜底关键字 |
| 文档 | `title` / `intro` / `version` / `output` | 标题、导语、版本、输出路径 |
| 响应 | `responseType` / `pageType` / `pageListField` | 统一响应包装、分页包装、列表字段名 |
| 认证 | `auth` | 认证请求头、说明与示例值 |
| 推送 | `extraTypes` / `pushTopics` / `pushTypeField` | 异步报文结构、主题清单、主题字段名 |
| 推送规则 | `pushRules` / `pushCallbackVerify` | 订阅与投递规则、回调验签（Markdown 行） |
| 数据字典 | `organization` / `datasets` / `identifiers` | 接口组织方式、数据集字段字典、标识约定 |
| 补充章节 | `retryPolicy` / `checklist` / `faq` | 重试策略、联调清单、常见问题 |
| 示例 | `specialSamples` / `nameSamples` / `envelopeSamples` | 固定示例值，避免出现 `"string"` |
| 错误码 | `errorCodeFiles` / `errorCodePattern` / `errorCodePrefixes` | 错误码来源文件、提取正则、收录码段 |
| 脱敏 | `internalMarkers` / `internalRemarkTags` | 内部标识黑名单与需剔除的备注前缀 |

完整键、默认值与取值示例见 `references/java-spring.md`。

## 已知限制

- 脚本只解析 Java 源码，不支持 Kotlin、JAX-RS、WebFlux 函数式路由。
- 不支持 Java `record` 的组件字段；使用 `record` 作为请求/响应模型时，字段表需要手工补。
- 使用正则加掩码解析，不构建语法树；超长泛型、跨行注解实参等极端写法可能解析不到。
- 统一响应若由 `ResponseBodyAdvice` 在运行时包装，脚本看不到包装动作，需要显式配置 `responseType`。
- 异步推送/回调结构不在路由签名上，必须登记到 `extraTypes` / `pushTopics`，否则不会被检查也不会输出。
- 同名类跨模块解析可能取错，需用 `srcRoots` 或配置缩小范围。

## 适用与不适用

| 场景 | 是否适用 |
| --- | --- |
| 生成或刷新面向客户的通用接口文档、开放接口文档 | 适用 |
| 补齐或修复喂给文档的源码注释 | 适用 |
| 发布前审计文档覆盖率 | 适用 |
| 编写 OpenAPI / Swagger 注解 | 不适用，产物不同 |
| 只服务内部的管理接口 | 不适用，除非确实需要客户文档 |

## 参考

- `SKILL.md`：skill 入口与完整工作流
- `references/doc-contract.md`：文档契约与各语言写法
- `references/doc-structure.md`：输出标准与交付检查
- `references/stack-recipes.md`：各技术栈的扫描配方
- `references/java-spring.md`：脚本用法与配置参考
