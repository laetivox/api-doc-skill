# Javadoc 契约（接口文档数据源）

文档生成器只读取 Javadoc，不读取 `@ApiModelProperty` 等注解文本（JSON 字段名除外）。
因此注解里写了说明 ≠ 文档里有说明：字段必须在声明上方写 `/** */`。

> 下文示例中的 `ApiResponse` / `PageResult` / `XxxVO` / `XxxInput` 仅为占位，
> 实际名称以目标项目为准；响应包装类与分页类名在 `api-doc.config.json` 的
> `responseType` / `pageType` 中配置。

## 1. 方法级标签

每个对外路由方法必须包含：

```java
/**
 * 简短说明（可保留开发视角的细节）
 *
 * @param input 请求体含义：关键字段、单位、格式、可选值
 * @return 返回对象的业务含义，而不是"返回结果"
 * @apiName 查询订单列表
 * @apiDesc 按商户与时间范围分页查询订单（面向客户的说明，可选；缺省用正文）
 * @apiScope common
 */
@PostMapping("/list")
public ApiResponse<PageResult<XxxVO>> list(@RequestBody @Valid XxxInput input) {
```

规则：

- `@apiScope` 必须且只能有一个，取值必须在配置的 `scopes` 集合内（默认 `common` / `customer`）。这是文档筛选的唯一依据。
- `@apiName` 必填，标题即客户看到的接口名，来源于现有文档章节名或接口语义，不要用方法名。
- `@param` 必须与参数名逐一对应，一个不多一个不少；`@RequestParam` 参数同样需要。
- 非 `void` 方法必须有 `@return`，描述业务含义；`void` 或包装类泛型为 `Void` 时写"无业务数据（data 恒为 null）"。
- 不要写代码里不存在的枚举值、取值范围、错误码；无法从代码确认的写 `待确认`。
- 已有注释与代码矛盾时，以代码为准修正，并在该条注释末尾标注"（原注释与代码不一致，已按代码修正）"。

## 2. 字段

```java
    /**
     * 商户ID
     */
    @NotNull(message = "商户ID不能为空")
    private Integer merchantId;
```

- 注释写在字段声明上方；禁止行尾 `//` 说明（生成器读不到）。
- 有默认值时写明"默认 x"；必填由 `@NotNull/@NotBlank/@NotEmpty` 自动推导，注释里不必重复"必填"。
- 时间字段写明格式（`yyyy-MM-dd`、`yyyy-MM-dd HH:mm:ss`、`yyyy-MM`），生成器据此推导示例值。
- 可空语义要写清（"未绑定商户时为 null"），这是接入方最常问的问题。
- 内部实现细节（缓存、序列化、下游服务、网关、消息队列、内部系统代号）不要写进字段说明。

## 3. 枚举式字段

生成器按以下顺序推导示例值，写法可直接影响示例质量：

1. `@Pattern(regexp = "^(dept|site|terminal)$")` → 取第一个合法值。
2. `@ApiModelProperty(value = "资源类型：dept | site | terminal")` → 识别 `a | b` 形式取第一个。
3. 注释里出现 `yyyy-MM-dd HH:mm:ss` 等格式 → 生成对应格式的时间。
4. 字段初始化值（`= 1`）→ 直接使用。

因此枚举字段尽量保留 `@Pattern` 或"a | b | c"的描述写法；无法枚举时用 `specialSamples` 固定示例值。

## 4. 对外类型与 JSON 字段名

- `LocalDateTime`/`LocalDate`/`Date` 等在 JSON 中是字符串，文档统一显示 `String`。
- 结构体显示为 `Object` / `Object[]`，字段在表格中用点号路径展开（`data.items[].orderId`）。
- 字段名以报文为准：`@JsonProperty("ref_id")`、`@JSONField(name = "key")` 会覆盖 Java 字段名。新增重命名注解时无需改注释，但不能改字段名。
- 推送报文与查询接口使用不同的序列化器时，两边的注释都要写清（例如查询用 `name`、推送用 `key`）。

## 5. 分类与标签

- 通用接口（如 `@apiScope common`）：向全部客户开放，进入通用接口文档。
- 客户专用接口（如 `@apiScope customer`）：按客户授权开放，进入对应客户文档。
- 推送结构不在方法签名上，需在 `api-doc.config.json` 的 `extraTypes`（lint 范围）与 `pushTopics`（文档章节）中登记，否则不会被扫描或输出。

## 6. 常见错误

| 写法 | 问题 |
|---|---|
| `@param input 入参` | 描述为空泛，生成器不报错但文档无信息量 |
| `@return 返回结果` | 触发警告（描述过于笼统） |
| `@param list` 而方法参数是 `inputs` | 报"多余的 @param / 缺少 @param" |
| 字段只有 `@ApiModelProperty` | 报"字段缺少上方 Javadoc" |
| `private Integer siteId; // 商户` | 报"字段说明用了行尾注释" |
| 缺少 `@apiScope` | 该接口不会进入任何文档 |
