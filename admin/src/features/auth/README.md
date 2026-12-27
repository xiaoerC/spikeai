# `admin/src/features/auth` 目录契约

## 概述

管理后台独立认证登录页与自主改密弹窗特性目录。

## 接口契约

- `[AdminLoginPage.tsx:AdminLoginPage]`: 管理后台独立账号登录页面，零硬编码凭据。
- `[AdminChangePasswordModal.tsx:AdminChangePasswordModal]`: 管理员自主改密弹窗，成功后强制全端令牌失效并跳转登录页。
