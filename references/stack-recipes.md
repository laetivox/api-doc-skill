# 各技术栈扫描配方

目标：在陌生项目里快速定位"路由 / 请求模型 / 响应模型 / 必填规则 / 报文名 / 错误码 / 异步报文"。契约本身见 `doc-contract.md`，输出格式见 `doc-structure.md`。

先跑一条命令摸清语言与框架，再按对应小节扫描：

```bash
# 任选：看构建文件、依赖清单、源码目录
ls pom.xml build.gradle package.json go.mod *.csproj composer.json requirements.txt pyproject.toml 2>/dev/null
```

## Java / Spring Boot（含 Kotlin）

| 目标 | 位置 |
|---|---|
| 路由 | `@RestController` 类 + `@RequestMapping` / `@GetMapping` / `@PostMapping` …；类级前缀 + 方法级路径 |
| 请求模型 | `@RequestBody` 类型；`@RequestParam` / `@PathVariable` 参数 |
| 响应模型 | 方法返回类型（可能被 `ResponseBodyAdvice` 统一包装） |
| 必填 | Bean Validation：`@NotNull` / `@NotBlank` / `@NotEmpty` |
| 报文名 | `@JsonProperty` / `@JSONField(name=)` / `@JsonNaming` |
| 错误码 | `ExceptionEnum` 一类枚举 + `@RestControllerAdvice` |
| 异步报文 | 消息监听器（MQ 消费者）里的 payload 类 |

要点：先确认统一响应包装类（`ApiResponse` / `Result` / `ServerRes`…）和分页包装类，它们决定文档第三章与示例外层。项目若已提供脚本，直接跑 `scripts/javadoc_lint.py` 与 `scripts/gen_api_doc.py`（配置见 `java-spring.md`）。

## Node / TypeScript：NestJS

| 目标 | 位置 |
|---|---|
| 路由 | `@Controller('path')` + `@Get/@Post/@Put/@Delete/@Patch`；注意 `@Controller({ path, version })` |
| 请求模型 | `@Body()` 的 DTO 类；`@Query()` / `@Param()` |
| 响应模型 | 方法返回类型或 `@ApiResponse` 的 type；全局拦截器可能包装成 `{ code, message, data }` |
| 必填 | `class-validator`（`@IsDefined` / `@IsNotEmpty`）或 zod 非 optional |
| 报文名 | `class-transformer` 的 `@Expose({ name })`；`@Transform` |
| 错误码 | `HttpException` 子类、错误码常量表、异常过滤器 |
| 异步报文 | `@OnEvent`、消息消费者、webhook 处理器 |

要点：全局 `ValidationPipe` 可能开启 `transform`/`whitelist`，字段名以实际响应为准；`@nestjs/swagger` 的 `@ApiProperty` 不算文档来源，说明仍要写到注释或 DTO 上方。

## Node / TypeScript：Express / Fastify / Koa

| 目标 | 位置 |
|---|---|
| 路由 | `router.get('/path', handlers)`、`app.post(...)`、Fastify `fastify.get('/path', { schema })` |
| 请求模型 | zod / joi / yup schema，或 TS 接口类型 |
| 响应模型 | handler 中 `res.json({...})` 的结构；统一响应中间件 |
| 必填 | schema 的 `required` / zod 非 `optional()` |
| 报文名 | schema 字段名即报文名；注意 ORM 实体到 DTO 的映射 |
| 错误码 | 错误中间件里的常量、`error.code` 定义 |
| 异步报文 | webhook 路由、队列消费者 |

要点：Express 项目常见"没有模型定义"，此时以实际 `res.json` 结构与 schema 为准；若只有 ORM 实体，需确认序列化时是否剔除内部字段。

## Python：FastAPI

| 目标 | 位置 |
|---|---|
| 路由 | `APIRouter` + `@router.get/post/...`；`include_router(prefix=...)` |
| 请求模型 | Pydantic 模型（`BaseModel`）；`Query` / `Path` 参数 |
| 响应模型 | `response_model=` 或返回注解；可能有统一 `JSONResponse` 包装 |
| 必填 | Pydantic 字段无默认值即必填；`Field(...)` |
| 报文名 | `Field(alias="ref_id")` / `serialization_alias` |
| 错误码 | 自定义异常 + `exception_handler`；错误码枚举/常量 |
| 异步报文 | webhook 路由、Celery 任务中的消息结构、回调 payload 模型 |

要点：FastAPI 会按模型生成 schema，但 `title`/`description` 与客户文档不是一回事，仍按契约写 docstring。

## Python：Django REST Framework / Flask

| 目标 | 位置 |
|---|---|
| 路由 | `urls.py` 的 `path`/`re_path`、DRF `router.register`；Flask `@bp.route` |
| 请求模型 | DRF `Serializer` 字段；Flask 的 marshmallow schema 或手工校验 |
| 响应模型 | `serializer.data` 结构、`fields` 声明 |
| 必填 | `required=True`（默认即必填）、`allow_null` |
| 报文名 | `source=`、`SerializerMethodField`；注意字段名与模型字段不同 |
| 错误码 | 自定义异常类、错误码常量模块 |
| 异步报文 | Celery 任务、webhook 视图 |

要点：DRF 的 `ViewSet` 一个类会产生多个路由，逐个方法核对 scope 与说明；`@action` 需单独列出。

## Go

| 目标 | 位置 |
|---|---|
| 路由 | gin/echo/chi 的 `r.POST("/path", h)`、`Group("/prefix")`；net/http 的 `HandleFunc` |
| 请求模型 | 请求结构体；`ShouldBindJSON` / `Bind` 的 target |
| 响应模型 | handler 中 `c.JSON(...)` 的结构；统一响应封装函数 |
| 必填 | `binding:"required"` / `validate:"required"` |
| 报文名 | 结构体 tag `json:"ref_id"` |
| 错误码 | 错误码常量表 / `errors.New` 集合 |
| 异步报文 | 消费者、回调 handler |

要点：Go 项目常有手写 swaggo 注释（`// @Summary` 等），可作参考，但接口标题仍以契约标记为准；`omitempty` 字段在响应中可能不出现，文档需说明。

## C# / ASP.NET Core

| 目标 | 位置 |
|---|---|
| 路由 | `[ApiController]` + `[HttpGet("path")]` / `[HttpPost]`；`[Route]` 前缀 |
| 请求模型 | action 参数中的 DTO/record；`[FromBody]` / `[FromQuery]` |
| 响应模型 | `ActionResult<T>` 的 T；或有统一 `ApiResult<T>` |
| 必填 | `[Required]`、可空引用类型 |
| 报文名 | `[JsonPropertyName("ref_id")]`、全局 `JsonNamingPolicy` |
| 错误码 | 错误码枚举 / `ProblemDetails` 扩展 |
| 异步报文 | 事件处理器、webhook controller |

要点：`record` 类型的位置参数即字段；XML 文档注释需项目开启 `GenerateDocumentationFile` 才有内容，否则以代码为准。

## PHP / Laravel

| 目标 | 位置 |
|---|---|
| 路由 | `routes/api.php` 的 `Route::post`、`Route::apiResource`、控制器 `__invoke` |
| 请求模型 | `FormRequest` 的 `rules()`；或控制器内 `$request->validate()` |
| 响应模型 | `ApiResource` 的 `toArray()`；或控制器 `response()->json()` |
| 必填 | 校验规则中的 `required` |
| 报文名 | Resource 中的键名（常与模型字段不同，如 `snake_case`） |
| 错误码 | 异常类、错误码常量、`Handler` 中的映射 |
| 异步报文 | 队列 Job、webhook 路由 |

要点：`apiResource` 一次生成 5 个接口，逐个确认是否对外；资源集合会包一层 `data`，需按实际响应描述。

## 陌生技术栈的通用提取顺序

1. 找路由注册点：搜索语言惯用的路由声明（`route`、`router`、`@GetMapping`、`HandleFunc`、`Route::`、`app.Map`）。
2. 从每个路由函数回溯：入参类型 → 模型定义 → 字段上的校验/序列化声明。
3. 找统一响应：搜索全局中间件、拦截器、`response` 包装函数。
4. 找错误码：搜索 `code`、`error`、`Exception`、`Error` 的定义文件。
5. 找异步报文：搜索消息监听、webhook、回调路径。
6. 结果写进扫描清单（文件路径 + 类/函数名），再开始按契约补注释。
