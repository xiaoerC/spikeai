# `app.services.llm` 多协议 LLM 网关与可观测指标服务层

承载多厂商上游大模型协议适配、SSRF 与凭据安全防线、流式思考链分离以及模型实时透明运行指标追踪。

## 同级源码文件

- `[think_parser.py:ThinkStreamParser]`：流式 `<think>...</think>` 跨分片状态机分离器。
- `[metrics_tracker.py:ModelMetricsTracker]`：Redis 优先、降级进程内滑动窗口的模型 TTFT、成功率、截断率与负载水位统计。
- `[clients.py:stream_provider_chunks]`：事件循环级共享 `httpx.AsyncClient` 连接池 (含 SSRF 重定向钩子) 与 OpenAI / Anthropic / Gemini / Ollama 四协议流式解析器。
- `[gateway.py:stream_llm_completion]`：目标模型解析与密文解密 (`[gateway.py:resolve_llm_target]`)、无 DB 连接态流式生成及封顶计费结算 (`[gateway.py:calculate_actual_cost]`)。
- `[provider_service.py:validate_provider_probe]`：C 端公开模型目录装配 (`[provider_service.py:list_public_models]`) 与防改址窃密的上游渠道只读探活校验。
