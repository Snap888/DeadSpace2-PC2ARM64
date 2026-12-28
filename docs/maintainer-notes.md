# 维护说明

## 版本约定

- 从 **R1.0.0** 起，Android 与 iOS 共用一份版本和构建号。发行名为 `R` 加三段应用版本号。Android versionName 与 iOS CFBundleShortVersionString 一致，versionCode 与 CFBundleVersion 共用递增整数。正式构建号需高于已分发的测试包。首份记录见 [1.0.0（95）](../work/r100/version.json)。
- 每个发行版本必须同时包含 Android APK、iOS IPA、双端测试包、中文指南、英文指南和校验文件。只更新单个平台不构成完整发行。
- 开发记录使用 `dev-020` 这样的编号。只做分析或实测的轮次会标出复用的安装包。
- 历史安装包记录保留实际的 `0.2.x-internal` 版本名及 Android versionCode。首批补录的末项是 [dev-044](versions/dev-044.json)，对应 `0.2.21-internal`（23）。
- `R` 前缀预留给项目所有者确定的正式版。开发记录和测试包均不自动取得正式版编号。
- Android 与 iOS 作为同一发行单元同步构建、测试和分发。

## 工程目录

| 位置 | 内容 |
| --- | --- |
| `android/game`、`config` | 移植入口、模块配置和手工补充的入口信息 |
| `ext` | 宿主、翻译工具、依赖的源码和上游许可 |
| `tools`、`work/tools` | 构建、适配、检查和仓库同步脚本 |
| `work/android`、`work/ios` | 两端的基础宿主和启动器 |
| `work/r*`、`work/tests`、`work/docs` | 各阶段的增量源码、探针、测试和说明 |

## 范围和复现限制

Git 历史收录经筛选的源码、许可、工具、说明和版本校验值。经核验的安装包和测试指南通过同一 GitHub 仓库的 Releases 分发。原版游戏、游戏数据、生成的源码与数据表、签名材料、存档和设备原始证据保存在本地。

干净检出不包含完整的构建输入。增量打包需要本地的合法游戏副本、前序产物、平台工具链及各自的签名环境。使用第三方组件时需遵守随附的许可和致谢。
