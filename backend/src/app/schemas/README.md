# `app.schemas` 请求与响应数据契约层

集中维护全站 Pydantic v2 强类型接口模型，供 OpenAPI 导出与 `@spikeai/api-types` 自动类型生成使用。

## 同级源码文件

- `[common.py:ApiResponse]`：重导出统一响应信封 `ApiResponse` 与分页结构 `PaginatedData`。
- `[health.py:HealthData]`：存活与就绪探针强类型响应模型。
- `[auth.py:AuthTokenData]`：C 端注册、登录、令牌轮换、登出与改密契约。
- `[user.py:UserProfileData]`：C 端用户资料与邀请概览契约。
- `[wallet.py:WalletBalanceData]`：C 端双币钱包余额、流水、每日签到与打赏契约。
- `[character.py:CharacterListItem]`：角色市场、详情、互动、评论、打赏及 SillyTavern V2/V3 角色卡解析导入导出契约。
- `[community.py:CommunityLeaderboardsData]`：社区角色/创作者排行榜、创作者公开主页、题材标签目录与公开系统酒馆预设契约。
- `[upload.py:UploadImageData]`：后端对象存储流式图片上传响应契约。
- `[world_book.py:WorldBookRecallResult]`：单轨世界书、词条、混合召回命中与 SillyTavern JSON 导入导出契约。
- `[mod.py:ActiveModPatchSummary]`：Mod 广场、付费购买、激活权限矩阵与提示词补丁契约。
- `[llm.py:PublicLLMModelListData]`：多协议 LLM 流式分片、目标快照与 C 端公开模型指标契约。
- `[tavern.py:TavernPresetData]`：酒馆模块化提示词、采样参数、宏格式与受控正则沙箱契约。
- `[tts.py:TTSSynthesizeRequest]`：TTS 白名单音色目录与语音合成请求契约。
- `[chat.py:TimeLocationState]`：对话会话、DAG 剧情分支树、消息节点、38 变量主控台与 6-Tab 叙事状态机契约。
- `[admin_auth.py:AdminMeResponse]`：管理后台登录、刷新、改密与动态菜单树契约。
- `[admin_rbac.py:RoleOut]`：管理后台组织部门树、权限树、动态角色与管理员管理契约。
- `[admin_finance.py:AdminWalletTransactionOut]`：管理后台财务流水、人工调账与反向冲正契约。
- `[admin_audit.py:AuditLogOut]`：不可篡改审计日志只读响应契约。
- `[admin_ops.py:AdminDashboardOverviewOut]`：管理后台大盘聚合、C 端用户治理与加密 LLM 渠道/模型/沙箱契约。
- `[admin_content.py:AdminCharacterDetailOut]`：管理后台角色卡审核、分支感知对话审计、系统酒馆预设与世界书风控契约。
