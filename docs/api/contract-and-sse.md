# SpikeAI v2 API 契约与结构化 SSE 协议规范

> **Owner**: Backend & Frontend Architecture · **Status**: Active · **相关决策**: [ADR-0003](../adr/0003-三段短事务SSE与CSO资金行锁账本.md) · [ADR-0004](../adr/0004-可插拔叙事管线与多协议LLM网关.md) · [ADR-0006](../adr/0006-前后台React19同构与OpenAPI单真源契约.md)

本文档定义 SpikeAI v2 前后台（`frontend/`、`/admin`）与后端（`backend/`）之间的统一 REST 响应信封、请求头规范、标准错误码字典以及三段短事务流式对话 SSE 协议。全量接口类型由后端 OpenAPI 自动生成至 `packages/api-types/src/openapi.d.ts`（同步命令：`pnpm run gen:api-types`）。

---

## 一、 公共请求头、路径隔离与认证契约

| 维度 | C 端契约 (`frontend/`) | 运营后台契约 (`admin/`) |
| :--- | :--- | :--- |
| **路由前缀** | `/api/v1/*`（不含 `/admin/*`） | `/api/v1/admin/*` |
| **认证头** | `Authorization: Bearer <client_jwt>` | `Authorization: Bearer <admin_jwt>` |
| **JWT 隔离** | `JWT_CLIENT_SECRET` · `aud = "spikeai:client"` | `JWT_ADMIN_SECRET` · `aud = "spikeai:admin"` |
| **幂等头（写资金/发消息必传）** | `Idempotency-Key: <uuid-v4>` | `Idempotency-Key: <uuid-v4>`（调账/敏感变更） |
| **全链路追踪头** | 请求可选传、响应必回写 `X-Request-ID` | 请求可选传、响应必回写 `X-Request-ID` |

* 任一端使用另一端 JWT 访问跨端路由，后端必须统一拦截返回 `401 UNAUTHORIZED`，绝不泄漏目标资源是否存在。

---

## 二、 统一响应信封 (`ApiResponse[T]`)

除二进制流代理与 `text/event-stream` SSE 接口外，全部 JSON 接口统一采用标准信封结构：

### 1. 成功响应
```json
{
  "code": "OK",
  "message": "success",
  "data": {},
  "request_id": "req_01JABC1234567890"
}
```

### 2. 分页响应 (`PageData[T]`)
```json
{
  "code": "OK",
  "message": "success",
  "data": {
    "items": [],
    "total": 0,
    "page": 1,
    "page_size": 20
  },
  "request_id": "req_01JABC1234567890"
}
```
* 所有列表接口统一限制 `page >= 1`、`1 <= page_size <= 100`（管理后台审计导出类分页上限 `<= 200`）。

### 3. 错误响应
```json
{
  "code": "INSUFFICIENT_BALANCE",
  "message": "账户星元余额不足，无法发起本次对话",
  "details": {
    "required_star_coins": 50,
    "available_star_coins": 12
  },
  "request_id": "req_01JABC1234567890"
}
```

---

## 三、 全局标准错误码字典

| 错误码 (`code`) | HTTP 状态 | 语义与前端/后台标准处置 |
| :--- | :--- | :--- |
| `OK` | `200` / `201` | 请求成功 |
| `VALIDATION_ERROR` | `422` | 入参校验失败；`details` 返回字段级错误，表单原位高亮提示 |
| `UNAUTHORIZED` | `401` | 未登录、令牌过期、已吊销或跨端 `aud` 不匹配；清空本地会话并跳转对应端登录页 |
| `FORBIDDEN` | `403` | 动态 RBAC 无权限或访问非本人私有资源；展示明确无权提示，不强退登录 |
| `NOT_FOUND` | `404` | 资源不存在或已逻辑删除 |
| `CONFLICT` | `409` | 唯一约束冲突、状态机非法流转或并发乐观锁版本过期；引导刷新重拉最新状态 |
| `IDEMPOTENCY_CONFLICT` | `409` | 相同 `Idempotency-Key` 正在处理中或请求载荷指纹不一致；禁止静默重试 |
| `INSUFFICIENT_BALANCE` | `402` | 双币钱包可用余额不足以覆盖本次预冻结额度；引导充值或切换低成本模型 |
| `RATE_LIMITED` | `429` | 触发 Redis 分级限流或并发流配额上限；遵循 `Retry-After` 响应头退避提示 |
| `SSRF_BLOCKED` | `403` | 渠道 URL 命中 `network_guard` 私网/回环/元数据安全红线；硬阻断并记审计日志 |
| `UPSTREAM_UNAVAILABLE` | `502` / `503` | 上游 LLM 渠道超时、鉴权失败或不可达；触发 Stage 3 自动解冻并返回友好重试提示 |
| `INTERNAL_ERROR` | `500` | 未预期服务端异常；绝不向客户端暴露堆栈或 SQL 明文，仅提示 `request_id` 供排错 |

---

## 四、 结构化 SSE 流式对话协议

### 1. 传输约定
* **消费方式**：前端**严禁**使用原生 `EventSource`（无法携带 `Authorization` 与 `Idempotency-Key` 请求头），统一使用 `fetch` + `ReadableStream` + `eventsource-parser` + `AbortController`。
* **响应头**：`Content-Type: text/event-stream; charset=utf-8`、`Cache-Control: no-cache, no-transform`、`X-Accel-Buffering: no`、`X-Request-ID: <id>`。
* **三段短事务边界**：建连前已完成 Stage 1 预冻结并释放数据库连接；推流中全程 0 DB 连接；结束前触发 Stage 3 实扣/退差并下发 `done` 或 `error` 终态事件。

### 2. 标准事件类型定义

每帧遵循标准 SSE `event: <type>\ndata: <json>\n\n` 格式，业务事件严格收敛为以下 6 种：

| 事件名 (`event`) | 触发阶段 | `data` JSON 核心字段与前端行为 |
| :--- | :--- | :--- |
| `meta` | Stage 1→2 建连首帧 | `{"stream_id","session_id","user_message_id","assistant_message_id","parent_id","hit_worldbook_ids":[],"model_id"}`；建立本地消息占位与 Inspector 命中记录 |
| `thinking` | Stage 2 推理中（可选） | `{"delta":"..."}`；写入 Zustand 流式瞬态思考折叠区（仅支持思考链模型下发） |
| `delta` | Stage 2 文本生成 | `{"delta":"...","seq":12}`；经帧率批处理追加至 Zustand 打字机缓冲，禁止触发整页列表重渲染 |
| `heartbeat` | Stage 2 保活（每 15s） | `{"ts":1760000000}`；防止反代空闲断连，前端重置看门狗计时器 |
| `done` | Stage 3 正常或中止清算完结 | `{"assistant_message_id","finish_reason":"stop|aborted|length","usage":{"prompt_tokens":0,"completion_tokens":0},"billing":{"charged_star_coins":0,"charged_moon_essence":0,"refunded_star_coins":0,"balance_star_coins":0,"balance_moon_essence":0}}`；提交最终消息进 TanStack Query 缓存并刷新钱包余额 |
| `error` | 任意阶段异常终结 | `{"code":"UPSTREAM_UNAVAILABLE","message":"...","refunded":true,"request_id":"..."}`；回滚或标记失败态，明确告知是否已解冻退回 |

### 3. 优雅中止协议
* 用户点击「停止生成」、切换分支或卸载对话组件时，前端必须同时执行：
  1. 立即调用 `AbortController.abort()` 释放本地流；
  2. 异步通知后端中止端点 `POST /api/v1/chat/streams/{stream_id}/stop`，由后端通过 Redis Abort 频道即时关闭上游 LLM 连接并进入 Stage 3 按已输出 Token 结算与退差。

---

## 五、 全量路由域分组总览

* **C 端业务域（`/api/v1/*`，`aud="spikeai:client"`）**：
  * `/health`、`/ready`：进程存活与 PostgreSQL/Redis 依赖就绪探针
  * `/auth/*`、`/users/*`、`/wallet/*`：注册登录、Refresh 轮换、资料与邀请统计、双币 CSO 账本、日签与升序行锁打赏
  * `/characters/*`、`/upload/*`：角色市场筛选、防 IDOR 详情、CRUD、SillyTavern V2/V3 角色卡导入导出、互动评论打赏及流式图片代理
  * `/worldbooks/*`、`/mods/*`：单轨世界书（`pgvector` HNSW + Aho-Corasick）与付费 Mod 凭证激活优先级矩阵
  * `/llm/models`、`/tavern/*`、`/tts/*`：公开可用模型透明指标目录、数据库持久化酒馆预设与安全正则、鉴权限流 TTS 合成
  * `/chat/*`：会话与消息管理、DAG 分支树（Fork/Switch/Truncate）、38 变量主控台、6-Tab 状态机及三段短事务 SSE 推流/中止
* **运营管理后台域（`/api/v1/admin/*`，`aud="spikeai:admin"` + 动态 RBAC）**：
  * `/admin/auth/*`、`/admin/dashboard/*`、`/admin/rbac/*`：后台鉴权与动态菜单树、实时聚合大盘、组织部门/权限树/防提权角色与管理员管理
  * `/admin/c-users/*`、`/admin/characters/*`、`/admin/chats/*`：C 端用户治理与踢下线、全站角色卡一致筛选与审核、分支感知只读对话审计
  * `/admin/finance/*`、`/admin/llm/*`、`/admin/tavern/*`、`/admin/audit/*`：强幂等调账与防重放冲正、`MultiFernet` 加密渠道与密钥轮换/探活/实时沙箱、系统酒馆与世界书风控、不可篡改审计日志检索
