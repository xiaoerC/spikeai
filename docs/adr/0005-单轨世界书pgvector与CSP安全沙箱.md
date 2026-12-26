# ADR-0005：单轨世界书 `pgvector` 与 CSP 安全沙箱

* **状态**：已采纳并生效
* **决策方**：Platform Architecture & Security
* **关联模块**：`backend/src/app/services/`、`backend/.agents/skills/pgvector-worldbook-rag/`、`frontend/src/`

## 背景与动机

角色扮演社区有两个高复杂度痛点：
1. **世界书双轨割裂与召回单一**：角色卡内嵌的 `character_book` 与用户全局独立世界书若存放在两套异构表/JSON 字段中，会导致编辑、权限、向量索引与混合检索全部写双份逻辑；纯关键词匹配漏掉同义隐喻，纯向量检索又漏掉专有名词精确触发；
2. **自定义状态面板 XSS 高危攻击面**：SillyTavern 生态的角色卡广泛内嵌富文本与 HTML/CSS/轻量 JS 状态栏（如好感度面板、属性卡片、MVU 叙事组件）；若直接用 `dangerouslySetInnerHTML` 渲染在主文档 DOM 中，恶意卡片脚本即可直接窃取用户 JWT、伪造扣费请求或污染整站状态。

## 决策

1. **单轨世界书存储与混合召回引擎**：
   * **单轨存储**：无论来源于角色卡导入的内嵌 `character_book` 还是创作者新建的独立世界书，统一落入单轨 `world_books` + `world_book_entries`（通过归属关联表绑定到角色或会话，严禁双轨并存）；
   * **混合召回流水线**：
     1. 必选注入：`constant = true` 的常驻设定条目；
     2. 毫秒级精确触发：基于 `pyahocorasick` 对近期对话滑窗执行 O(N) 关键词扫描（支持 `selective` 次级关键词与递归触发深度上限）；
     3. 语义增强召回：使用 PostgreSQL `pgvector` + HNSW 余弦索引检索高相似条目，与关键词命中结果按权重去重合并，严格遵循 Token 预算与 `insertion_order` 截断；
     4. **安全降级**：当外部 Embedding 渠道不可用、未配置或超时时，自动平滑降级为「常驻条目 + Aho-Corasick 关键词召回」并记录降级指标，绝不阻塞或中断主对话。
2. **双层前端内容安全沙箱（DOMPurify + CSP Iframe）**：
   * **轻量富文本层**：角色简介、对话正文与 Markdown 渲染中涉及的 HTML 片段，必须先经严格白名单配置的 `DOMPurify.sanitize()`（禁用 `<script>`、`<iframe>`、事件处理器与 `javascript:` 协议）后方可渲染；
   * **状态面板强隔离层**：角色卡自定义状态栏与复杂 HTML 卡片一律隔离渲染于独立 `<iframe sandbox="allow-scripts">`（**硬性禁止同时声明 `allow-same-origin`**，确保沙箱处于不透明 Origin，彻底隔绝父页 Cookie、`localStorage` 与同源 API）；
   * 沙箱文档内注入严格 CSP（禁用外部网络请求 `connect-src 'none'`、禁用表单提交 `form-action 'none'`、禁用导航逃逸），父子通信仅通过校验 `event.source === iframe.contentWindow` 与白名单消息 Schema（如高度自适应、状态变量只读同步）的 `postMessage` 通道完成。

## 备选方案与权衡对比

| 备选方案 | 优点 | 淘汰原因 |
| :--- | :--- | :--- |
| **引入独立向量数据库（Milvus / Qdrant）** | 千万级向量吞吐高 | 增加额外有状态集群运维成本，且无法与业务权限/世界书状态做单库原子事务过滤；单角色/用户级世界书规模下 PostgreSQL `pgvector` HNSW 延迟已稳定在毫秒级。 |
| **仅用正则或 `DOMPurify` 在主 DOM 渲染状态面板** | 高度自适应最简单 | 无法安全承载自定义 CSS 作用域隔离与交互状态卡片，一旦白名单放宽即引发主站 XSS 盗号。 |
| **彻底禁用所有 HTML 状态面板** | 攻击面最小 | 丧失对叙梦 / SillyTavern 高品质角色卡核心视觉沉浸感与状态栏玩法的支持。 |

## 影响、代价与约束

* **正向收益**：一套世界书代码同时覆盖内嵌卡与全局书，精确词不漏召、语义词有补全、Embedding 故障不断服；在保留丰富状态卡片表现力的同时，从浏览器安全模型层面杜绝角色卡 XSS 窃密。
* **代价**：需维护 `pyahocorasick` 自动机按世界书版本缓存失效策略；前端需封装统一的 `<SandboxFrame />` 组件处理主题 Token 透传与安全高度回传。

## 复审触发条件

* 当全站公开世界书向量规模突破千万级且 HNSW 内存占用影响主库交易事务时，复审将向量检索迁移至独立 PostgreSQL 只读副本或专用向量存储。
