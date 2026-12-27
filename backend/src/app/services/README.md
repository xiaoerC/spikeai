# `app.services` 领域业务服务层

承载无 HTTP 传输细节耦合的领域业务逻辑、短事务编排与安全策略落地。

## 同级源码文件

- `[auth_service.py:AuthService]`：C 端注册（含邀请奖励原子发放）、登录、Refresh Token 轮换重放吊销、登出与改密。
- `[user_service.py:UserService]`：C 端用户资料查询、编辑与邀请汇总。
- `[wallet_service.py:WalletService]`：CSO 双币悲观行锁账本、升序防死锁打赏、每日签到与聊天三段短事务预冻结原语。
- `[card_codec_service.py:parse_character_card_png]`：SillyTavern V2/V3 PNG (`tEXt`/`iTXt`) 与 JSON 无损编解码、像素/Chunk 防炸弹护栏与安全序言预览。
- `[character_service.py:CharacterService]`：角色市场多维筛选、防 IDOR 详情、CRUD、审核态守卫及导入单轨世界书/导出角色卡服务。
- `[character_interaction_service.py:CharacterInteractionService]`：角色卡点赞、收藏、评分、关注创作者、评论及复用 CSO 账本的打赏服务。
- `[community_service.py:CommunityService]`：实时 SQL 聚合社区榜单、创作者公开档案、全站题材标签目录与公开系统预设服务。
- `[mod_service.py:ModService]`：Mod 广场检索、创作者 CRUD、发布状态机与跨切片激活补丁重导出。
- `[mod_activation_service.py:ModActivationService]`：付费 Mod 升序双锁 90/10 购买、凭证强校验激活、优先级矩阵重排与多锚点补丁聚合。
- `[tree_service.py:get_branch_ancestor_chain]`：基于递归 CTE 的 DAG 剧情树祖先链查询、React Flow 拓扑构建与分支 Fork/Truncate/Switch 服务。
- `[tts_service.py:synthesize_speech]`：白名单音色参数校验与异步 TTS 语音合成服务。
- `[admin_auth_service.py:login_admin]`：管理后台独立登录、令牌轮换、动态菜单树裁剪与自主改密。
- `[admin_rbac_service.py:list_department_tree]`：组织部门、权限树、角色与管理员动态 RBAC 及绝对防提权防线。
- `[admin_finance_service.py:adjust_user_wallet]`：后台财务流水查询、强幂等人工调账与单次防重放反向冲正。
- `[admin_audit_service.py:list_audit_logs]`：不可篡改审计日志多维只读分页查询。
- `[admin_ops_service.py:get_dashboard_overview]`：实时聚合运营大盘指标与 C 端用户档案/封禁踢下线治理。
- `[admin_llm_service.py:list_llm_providers]`：加密 LLM 渠道 CRUD、SSRF 拦截、MultiFernet 零停机密钥轮换、安全探活与单轮对话沙箱。
- `[admin_content_service.py:list_characters]`：全站角色卡多维一致筛选、审核状态流转与分支感知只读对话审计。
- `[admin_tavern_service.py:list_system_presets]`：系统酒馆预设维护、防 ReDoS 超时正则沙箱与全站世界书可见性治理。

## 子目录

- `worldbook/`：单轨世界书 Aho-Corasick 缓存自动机扫描、`pgvector` HNSW 语义混合召回平滑降级与 CRUD 服务。
- `llm/`：跨 Chunk `<think>` 状态机、模型实时指标追踪器、四协议 SSE/NDJSON 客户端、统一网关与公开目录服务。
- `tavern/`：防 ReDoS 超时正则引擎、防炸弹宏展开、DB 持久化 + Redis 版本缓存预设服务与提示词预算装配器。
- `chat/`：会话管理、38 变量主控台、6-Tab 叙事状态机与增量流过滤、6 步可插拔叙事管线及三段短事务 SSE 编排引擎。
