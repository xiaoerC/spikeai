# `app.api.v1` v1 接口路由层

承载 `/api/v1` 前缀下的全部 REST 与流式端点，所有 JSON 响应严格封装在 `ApiResponse[T]` 信封内。

## 同级源码文件

- `[router.py:api_v1_router]`：v1 全量子路由汇总注册入口。
- `[health.py:liveness_probe]`：进程存活探针 (`GET /api/v1/health`) 与核心依赖就绪探针 (`GET /api/v1/ready`)。
- `[auth.py:router]`：C 端认证路由（注册、登录、令牌轮换刷新、登出与改密）。
- `[user.py:router]`：C 端用户资料查看、编辑与邀请统计路由。
- `[wallet.py:router]`：C 端双币钱包余额、流水、每日签到与升序锁防死锁打赏路由。
- `[character.py:router]`：角色市场筛选、防 IDOR 详情、CRUD、SillyTavern V2/V3 角色卡导入导出及点赞/收藏/评分/关注/评论/打赏路由。
- `[community.py:router]`：社区排行榜、创作者公开主页、全站题材标签专题目录与公开系统预设广场只读路由。
- `[upload.py:router]`：后端流式对象存储图片魔数上传与防目录穿越文件读取代理路由。
- `[world_book.py:router]`：单轨世界书及词条 CRUD、SillyTavern JSON 导入导出与混合召回调测路由。
- `[mod.py:router]`：Mod 广场、付费购买、激活权限校验与优先级矩阵重排路由。
- `[llm.py:router]`：C 端公开可用模型目录与实时可观测指标（TTFT/成功率/负载）路由。
- `[tavern.py:router]`：系统与个人酒馆预设 CRUD 及受控安全正则测试路由。
- `[tts.py:router]`：已认证且限流的白名单音色目录与 TTS 语音合成路由。
- `[chat.py:router]`：对话会话、DAG 分支树操作（Fork/Switch/Truncate）、38 变量主控台、6-Tab 状态机及三段短事务 SSE 推流/中止路由。

## 子目录

- `admin/`：运营管理后台独立鉴权路由子包（认证、仪表盘、动态 RBAC、C 端治理、角色审核、对话审计、财务冲正、加密 LLM 渠道、酒馆风控与不可篡改审计日志）。
