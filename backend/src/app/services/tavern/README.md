# `app.services.tavern` 酒馆预设、宏展开与受控正则装配服务层

负责酒馆预设全量 DB 持久化与版本缓存、单遍防炸弹宏展开、防 ReDoS 超时正则执行以及确定性提示词预算裁剪。

## 同级源码文件

- `[safe_regex.py:apply_safe_regex_scripts]`：基于 `regex` 的 0.2 秒超时防 ReDoS 正则批处理与单条测试 (`[safe_regex.py:test_safe_regex_script]`)。
- `[macro_engine.py:expand_macros]`：单遍线性酒馆宏变量替换引擎 (`{{char}}` / `{{user}}` / `{{var:key}}` 等)。
- `[preset_service.py:TavernPresetService]`：系统/用户酒馆预设 DB 持久化、权限隔离与 Redis 版本缓存 (`[preset_service.py:build_preset_cache_key]`)。
- `[pipeline_assembler.py:assemble_tavern_prompt]`：模块化提示词编排、世界书深度注入、Mod 补丁合并与历史 Token 预算裁剪 (`[pipeline_assembler.py:TavernContextInput]` / `[pipeline_assembler.py:AssembledPromptBundle]`)。
