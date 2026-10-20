# 接口文档输出标准

生成的 Markdown 必须稳定符合本结构，便于客户阅读与后续版本 diff。

## 1. 章节骨架

```
# {title}
> 文档版本：{version} ｜ 生成日期：{date} ｜ 来源：源码 Javadoc 自动生成
> {intro}

## 目录
## 一、文档说明        1.1 适用范围 / 1.2 内容边界 / 1.3 阅读约定
## 二、接入说明        2.1 接入地址 / 2.2 认证方式 / 2.3 请求约定 / 2.4 权限范围
## 三、统一响应结构    3.1 响应包体 / 3.2 分页结构
## 四、接口总览        序号 | 接口 | 方法 | 路径
## 五、接口详情        5.1..5.n，每个接口四段
## 六、推送数据结构    6.1 主题清单，6.2.. 按结构分组（无推送则写"本文档不涉及消息推送"）
## 七、错误码
## 八、调用示例        每个控制器一个 curl
## 九、接口速查表
```

单个接口固定四段：

```
### 5.x {apiName}
**请求地址**：`POST /path`
**接口说明**：{apiDesc 或注释正文}
**请求参数**   | 字段 | 类型 | 必填 | 说明 |
**响应字段**（data 内结构）  | 字段 | 类型 | 说明 |
**请求示例**（json）
**响应示例**（json）
```

## 2. 字段表规则

- 请求参数：仅来自 `@RequestBody` DTO 与 `@RequestParam`/`@PathVariable`，按声明顺序；继承字段（如分页基类）排在前面。
- 必填：`@NotNull/@NotBlank/@NotEmpty` 为"是"，其余"否"；`@RequestParam(required = false)` 为"否"。
- 默认值：字段初始值或注释中的"默认 x"合并为一句，不要重复。
- 响应字段：以 `data` 为根展开；分页接口先列列表字段（`pageListField`，默认 `dataList`）再列元素字段，最后列其余分页字段。
- 结构体字段本身占一行（类型 `Object`/`Object[]`），随后按 `父字段.子字段` 展开；数组元素用 `[]` 标记。
- 嵌套深度上限 3 层，避免循环引用。
- 字段名使用报文名（`@JsonProperty` / `@JSONField` 优先）。

## 3. 示例规则

- 外层结构来自 `responseType` 指向的包装类字段，文档不硬编码字段名；若该类含 `code`/`message`/`timeStamp`，则分别填成功码、`envelopeSamples.message`（默认 `success`）与示例时间。
- 值来源优先级：`specialSamples` > 字段初始值 > `@Pattern` 枚举 > `@ApiModelProperty` 的 `a | b` 描述 > 注释中的时间格式 > `nameSamples` > 按类型占位。
- 特殊字段（回调地址、主题号等）通过 `specialSamples` / `nameSamples` 配置固定，避免出现 `"string"`。
- 请求示例只输出必填字段与带默认值的字段，避免把互斥条件（如 `queryTime` 与 `startTime/endTime`）同时列出。
- 推送报文用 `{"payload": {...}}`，主题字段取 `pushTypeField`（默认 `typeName`）对应的主题名。

## 4. 脱敏规则

客户文档中不得出现：类文件名后缀（Controller/Service/VO/DTO/Enum 等）、`@apiScope`/`@apiName`/`@apiDesc` 标签、包名、框架名、内部服务名、内部流程术语。
生成器内置黑名单（`internalMarkers`，可配置）并在写文件前断言，命中即失败。

接口范围描述使用"接口前缀 + 模块名"（模块名取控制器类注释首句），不要用类名。

## 5. 错误码

只收录对外可见的业务码段（`errorCodePrefixes` 配置，为空表示全部），按编号排序；
枚举来源为 `errorCodeFiles`（默认 `ExceptionEnum.java` / `ResultCode.java` / `ErrorCode.java`），
说明使用枚举原文，不改写、不补充处理建议。

## 6. 交付前检查

- [ ] linter：`错误 0`
- [ ] 生成器自检通过（接口数 = 路由数，无空值，无内部标识）
- [ ] 目录锚点可跳转，章节编号连续
- [ ] 至少抽查分页接口、嵌套对象接口、推送 payload、错误码四类内容
- [ ] 与上一版文档 diff，确认只包含预期变更（新增/删除接口、字段说明更正）
