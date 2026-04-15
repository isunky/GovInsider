---
name: "Goverment Insider"
author: "Sunky"
description: |
  Goverment Insider（政务内参）中文 skill。支持地域与领域初始化、信息采集、内参生成、
  本地保存、邮件发送、微信适配器占位接入和环境自检。
metadata:
  openclaw:
    emoji: "📰"
    keywords:
      - 政务内参
      - 政府简报
      - 领导摘要
      - 舆情预警
      - Goverment Insider
---

# Goverment Insider（政务内参）

面向中文政务场景的内参生成 skill，支持：

- 初始化配置：省份、地区、领域、邮箱
- 信息采集：依赖 OpenClaw 兼容 `online-search`
- 内容生成：完整稿件与简版摘要
- 发送通道：SMTP 邮件、OpenClaw 微信适配器占位接入
- 运行诊断：`自检`

## 标准命令

- `开通内参服务`
- `生成内参`
- `发送邮件版`
- `舆情预警`
- `状态`
- `帮助`
- `切换地域`
- `修改邮箱 user@example.com`
- `暂停推送`
- `恢复推送`
- `自检`

## 初始化流程

输入 `开通内参服务` 后，按顺序完成：

1. 省份
2. 地区
3. 领域
4. 邮箱

流程中支持 `返回`、`取消`、`跳过`。

## 真实限制

- 仓库配置优先读取 `config/user_config.json`
- 周末默认跳过自动推送
- 法定节假日依赖 `holiday_dates` 手动补充
- 微信默认不会假装成功；未接入适配器时会明确提示失败原因
- 搜索脚本缺失时会直接返回结构化错误，不再默默给空结果

详细说明见 [README.md](./README.md)。
