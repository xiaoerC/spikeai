# `frontend/src/services` 目录契约

## 概述

C 端前端网络通信、强类型 OpenAPI 接口客户端、结构化 SSE 流消费器、TanStack Query 单例与缓存键工厂目录。

## 接口契约

- `[http.ts:http]`: Axios 实例、Bearer 鉴权注入、`ApiResponseEnvelope` 解包（`code !== 0` 拒绝为 `[http.ts:ApiBusinessError]`）、401 单飞刷新与回调、`[http.ts:withIdempotencyHeader]`、`[http.ts:triggerBlobDownload]` 及 `[http.ts:fetchHealth]` / `[http.ts:fetchReady]` 连通探针。
- `[queryClient.ts:appQueryClient]`: 全局 TanStack Query v5 客户端单例与 `[queryClient.ts:clearAppQueryCache]` 清理方法。
- `[queryKeys.ts:queryKeys]`: 全站统一 TanStack Query 缓存键工厂，杜绝散落字符串漂移。
- `[authApi.ts:loginClient]`: C 端登录、注册、Refresh 轮换、登出与改密接口封装。
- `[userWalletApi.ts:fetchWalletBalance]`: 用户资料编辑、专属邀请统计、CSO 双币钱包余额、只追加资金流水与幂等每日签到接口封装。
- `[characterApi.ts:fetchCharacters]`: 角色市场三态标签筛选、详情、CRUD、SillyTavern V2/V3 PNG/JSON 导入导出、序言安全预览及点赞/收藏/评分/关注/评论/打赏接口封装。
- `[communityApi.ts:fetchCommunityLeaderboards]`: 社区角色/创作者排行榜、创作者公开主页、题材标签全目录与公开系统酒馆预设只读接口封装。
- `[uploadApi.ts:uploadImageFile]`: 后端对象存储流式图片上传代理客户端。
- `[chatSessionApi.ts:fetchChatSessions]`: 对话会话分页检索、创建、置顶/归档/重命名与删除接口封装。
- `[chatWorkbenchApi.ts:fetchSessionMessages]`: 对话消息链、DAG 分支树操作（Fork/Switch/Truncate）、38 变量主控台、6-Tab 状态机、中止推流、公开模型目录与鉴权 TTS 合成客户端。
- `[ecosystemApi.ts:fetchWorldBooks]`: 单轨世界书及词条 CRUD/召回调测、Mod 广场/付费购买/激活优先级矩阵及酒馆持久化预设/安全正则客户端。
- `[sseClient.ts:streamChatReply]`: 基于 `fetch` + `ReadableStream` + `eventsource-parser` + `AbortController` 的 6 事件结构化 SSE 消费客户端。

## 核心不变量

- 全部请求与响应 DTO 类型唯一派生自 `@/types/api`（`@spikeai/api-types`），零平行手写接口副本。
- 严禁使用原生 `EventSource`；所有写资金与流式发起请求均携带幂等键。
