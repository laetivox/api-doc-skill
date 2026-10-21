# 文档契约（API 文档的唯一数据源）

客户文档只能来自源码注释与代码本身。本契约与语言无关：同一套语义，各技术栈用各自习惯的注释语法表达。

核心原则：**注解/校验规则里写了说明 ≠ 文档里有说明**。字段说明必须写在该声明正上方的注释块里（行尾注释不算）。

## 1. 三个标记

每个对外路由必须在其文档注释中带：

| 标记 | 含义 | 是否必填 |
|---|---|---|
| scope | 该接口归属哪一份文档 | 必填，且只能有一个 |
| name | 客户看到的接口标题 | 必填 |
| description | 面向客户的接口说明 | 可选，缺省用注释正文 |

scope 的合法取值由项目约定（常见 `common` 通用接口 / `customer` 客户专用）。新增取值前先确认文档筛选逻辑会识别它，否则接口会静默消失。

## 2. 各技术栈的写法

语义相同，语法按下表落地。一个项目内只选一种写法并保持一致。

| 技术栈 | 注释形式 | 写法示例 |
|---|---|---|
| Java（Javadoc） | `/** ... */` | `@apiName 查询订单列表` / `@apiScope common` |
| Kotlin（KDoc） | `/** ... */` | 同上 |
| TypeScript / JavaScript（JSDoc/TSDoc） | `/** ... */` | `@apiName 查询订单列表` / `@apiScope common` |
| Python（docstring） | `"""..."""` | `:apiName: 查询订单列表` / `:apiScope: common` |
| Go | 函数上方 `//` | `// @apiName 查询订单列表` / `// @apiScope common` |
| C#（XML Doc） | `/// <summary>` | `<apiName>查询订单列表</apiName>` |
| PHP（DocBlock） | `/** ... */` | `@apiName 查询订单列表` |
| Ruby（YARD） | `#` | `@apiName 查询订单列表` |

完整示例（Go / Python / TS）：

```go
// ListOrders 分页查询订单
//
// @apiName 查询订单列表
// @apiDesc 按商户与时间范围分页查询订单
// @apiScope common
func (h *Handler) ListOrders(c *gin.Context) { ... }
```

```python
@router.post("/list")
def list_orders(payload: OrderQuery):
    """分页查询订单

    :apiName: 查询订单列表
    :apiDesc: 按商户与时间范围分页查询订单
    :apiScope: common
    """
```

```ts
/**
 * 分页查询订单
 * @apiName 查询订单列表
 * @apiDesc 按商户与时间范围分页查询订单
 * @apiScope common
 */
@Post('list')
list(@Body() dto: OrderQueryDto) { ... }
```

## 3. 方法级规则

- name 用业务语义，不要用函数名；应能直接作为文档章节标题。
- description 写给客户看；技术细节可以留在注释正文里，但不要进入 description。
- 参数说明必须与真实参数名逐一对应，不多不少（查询参数、路径参数同样需要）。
- 非空返回值必须有返回说明，描述业务含义而不是"返回结果"；无数据时写明"无业务数据（data 恒为 null）"。
- 不要写代码里不存在的枚举值、取值范围、错误码；无法确认的写 `待确认`。
- 注释与代码矛盾时，以代码为准修正，并在该条注释末尾标注"（原注释与代码不一致，已按代码修正）"。

## 4. 字段级规则

```java
    /**
     * 商户ID
     */
    @NotNull(message = "商户ID不能为空")
    private Integer merchantId;
```

- 说明写在字段/属性/结构体成员正上方；行尾 `//` 说明不算（解析器和 AI 都不应依赖它）。
- 必填由校验声明自动推导，注释里不必重复写"必填"：
  - Java：`@NotNull` / `@NotBlank` / `@NotEmpty`（Bean Validation）
  - TS/NestJS：`class-validator` 的 `@IsNotEmpty` / `@IsDefined` 等，或 zod 的非 optional 字段
  - Python：Pydantic `Field(...)` 无默认值、Django `required=True`
  - Go：`binding:"required"` / `validate:"required"`
  - C#：`[Required]`
  - PHP：Laravel 规则中的 `required`
- 有默认值时写明"默认 x"。
- 时间字段写明格式（`yyyy-MM-dd`、`yyyy-MM-dd HH:mm:ss`、`yyyy-MM`），示例值据此生成。
- 可空语义写清（"未绑定时为 null"），这是接入方最常问的问题。
- 内部实现细节（缓存、序列化框架、下游服务、网关、消息队列、内部系统代号）不写进字段说明。

## 5. 报文名（wire name）

文档用报文中的字段名，而不是源码里的变量名。常见重命名机制：

| 技术栈 | 机制 |
|---|---|
| Java/Spring | `@JsonProperty("ref_id")`、`@JSONField(name = "ref_id")`、`@JsonNaming` |
| NestJS / TS | `class-transformer` 的 `@Expose({ name: 'ref_id' })`、`@Transform` |
| Python | Pydantic `Field(alias="ref_id")` / `serialization_alias` |
| Go | 结构体 tag `json:"ref_id"` |
| C# | `[JsonPropertyName("ref_id")]` |
| PHP | Resource 层显式映射 |

推送/回调报文与查询接口使用不同序列化器时，两边注释都要写清（例如查询用 `name`、推送用 `key`）。

## 6. 示例值推导

按以下优先级取值，越靠前越优先：

1. 项目固定示例配置（回调地址、主题号等，避免出现 `"string"`）；
2. 字段默认值；
3. 枚举来源：正则/枚举注解（如 `@Pattern(regexp="^(a|b)$")`、Pydantic `Literal["a","b"]`、TS 联合类型 `'a' | 'b'`、Go `binding:"oneof=a b"`）；
4. 说明文字中的 `a | b | c` 枚举写法；
5. 说明文字中的时间格式；
6. 按类型占位（整数 0、布尔 false、字符串 `"string"`、日期按当前年份生成）。

所以枚举字段尽量保留机器可读的枚举声明，或在说明里用 `a | b` 写法。

## 7. 异步报文（推送 / 回调 / Webhook）

- 这类结构不在路由签名上，必须单独登记（范围清单 + 文档章节），否则既不会被检查也不会被输出。
- payload 类/结构体的字段同样适用第 4 节规则。
- 主题/事件类型字段（如 `typeName`、`event`）要在示例中取主题名称，不要留占位值。

## 8. 错误码

- 只收录对外可见的业务码段，来源是项目里的错误码定义（枚举、常量表、异常目录）。
- 说明使用定义原文，不改写、不补充处理建议。
- 若错误码分散在多个文件，先确认边界再收录，避免把内部错误码暴露给客户。

## 9. 常见错误

| 写法 | 问题 |
|---|---|
| `@param input 入参` | 描述空泛，能过检查但文档无信息量 |
| `@return 返回结果` | 描述过于笼统，需要重写 |
| 参数名对不上（`list` vs `inputs`） | 报"多余的参数说明 / 缺少参数说明" |
| 只在 `@ApiModelProperty` / `Field(description=)` 写了说明 | 检查项应报"字段缺少上方注释" |
| `private Integer siteId; // 商户` | 行尾注释，应移到上方 |
| 缺少 scope 标记 | 该接口不会进入任何文档 |
| 注释里写了代码中不存在的枚举值 | 误导接入方，必须删除或改 `待确认` |
