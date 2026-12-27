# `admin/src/features/tavern` 目录契约

## 概述

管理后台系统级酒馆预设版本维护、0.2s 防 ReDoS 正则安全测试沙箱与全站单轨世界书合规风控特性目录。

## 接口契约

- `[TavernOpsPage.tsx:TavernOpsPage]`: 酒馆运营与世界书风控主页面，组织「系统酒馆预设 / 0.2s 正则安全沙箱 / 全站世界书风控」多标签工作台及系统预设增删改入口。
- `[PresetFormModal.tsx:PresetFormModal]`: 系统级酒馆预设新建与编辑弹窗，支持采样参数配置以及提示词槽位、槽位排序与正则脚本 JSON 严格校验。
- `[RegexSandboxTab.tsx:RegexSandboxTab]`: 0.2s 防 ReDoS 正则安全测试沙箱标签页，展示命中替换次数、耗时、输出文本及超时熔断红色告警。
- `[WorldBooksModerationTab.tsx:WorldBooksModerationTab]`: 全站单轨世界书分页检索与合规风控标签页，支持含必填审计原因的公开可见性调整。
