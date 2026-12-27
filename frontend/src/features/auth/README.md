# `frontend/src/features/auth` 目录契约

## 概述

C 端全局身份认证交互特性模块（登录、注册、安全修改密码）。

## 接口契约

- `[AuthModal.tsx:AuthModal]`: 监听 `useAuthStore` 的自适应认证弹窗，支持邮箱登录、邀请码注册与全端吊销改密，零硬编码演示凭据。
