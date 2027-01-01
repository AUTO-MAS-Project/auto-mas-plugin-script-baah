<!-- auto-mas:i18n
{
  "display_name_i18n": {"de_DE":"BAAH-Adapter","sv_SE":"BAAH-adapter","zh_TW":"BAAH 專項","zh_CN":"BAAH 专项","en":"BAAH adapter","ja":"BAAH アダプター"},
  "description_i18n": {"de_DE":"BAAH-Instanzen und -Konten in AUTO-MAS verwalten.","sv_SE":"Hantera BAAH-instanser och konton i AUTO-MAS.","zh_TW":"在 AUTO-MAS 中管理 BAAH 託管與帳號。","zh_CN":"在 AUTO-MAS 中管理 BAAH 托管与账号。","en":"Manage BAAH instances and accounts in AUTO-MAS.","ja":"AUTO-MAS で BAAH の実行設定とアカウントを管理します。"},
  "tags_i18n": {"de_DE":["Blue Archive", "Skriptadapter"],"sv_SE":["Blue Archive", "Skriptadapter"],"zh_TW":["蔚藍檔案","腳本轉接"],"zh_CN":["蔚蓝档案","脚本适配"],"en":["Blue Archive","Script adapter"],"ja":["ブルーアーカイブ","スクリプト"]}
}
-->

<h1 align="center">AUTO-MAS · BAAH 专项</h1>

<p align="center">用 BAAH 托管《蔚蓝档案》，按账号管理脚本配置。</p>

<p align="center">
  <a href="https://github.com/AUTO-MAS-Project/auto-mas-plugin-script-baah/stargazers"><img alt="Stars" src="https://img.shields.io/github/stars/AUTO-MAS-Project/auto-mas-plugin-script-baah?style=flat-square"></a>
  <a href="https://github.com/AUTO-MAS-Project/auto-mas-plugin-script-baah/forks"><img alt="Forks" src="https://img.shields.io/github/forks/AUTO-MAS-Project/auto-mas-plugin-script-baah?style=flat-square"></a>
  <a href="https://github.com/AUTO-MAS-Project/auto-mas-plugin-script-baah/commits/main"><img alt="最近提交" src="https://img.shields.io/github/last-commit/AUTO-MAS-Project/auto-mas-plugin-script-baah?style=flat-square"></a>
  <a href="https://github.com/AUTO-MAS-Project/auto-mas-plugin-script-baah/graphs/contributors"><img alt="贡献人数" src="https://img.shields.io/github/contributors/AUTO-MAS-Project/auto-mas-plugin-script-baah?style=flat-square"></a>
  <a href="https://github.com/AUTO-MAS-Project/auto-mas-plugin-script-baah/actions/workflows/ci.yml"><img alt="CI" src="https://img.shields.io/github/actions/workflow/status/AUTO-MAS-Project/auto-mas-plugin-script-baah/ci.yml?style=flat-square"></a>
  <a href="https://pypi.org/project/auto-mas-baah-adapter/"><img alt="PyPI" src="https://img.shields.io/pypi/v/auto-mas-baah-adapter?style=flat-square"></a>
  <a href="https://github.com/AUTO-MAS-Project/auto-mas-plugin-script-baah/blob/main/LICENSE"><img alt="许可证" src="https://img.shields.io/github/license/AUTO-MAS-Project/auto-mas-plugin-script-baah?style=flat-square"></a>
</p>

<!-- maintainers:start -->
**主要负责人**　[@beichen24a1](https://github.com/beichen24a1)
<!-- maintainers:end -->

## 功能介绍

为不同账号选择已有的 BAAH 配置文件，也可以先生成一份国服推荐配置，再按使用的区服和模拟器调整。已有托管升级后继续沿用原账号、配置文件和备份。

## 首次使用

BAAH 插件 2.0.8 要求 AUTO-MAS 5.10.0-beta.4 及以上的 5.10 系列版本（低于 5.11）。v5.9.0 和 5.10.0-beta.1 用户继续使用各自版本内置的 BAAH 专项；其他不满足版本要求的用户请先升级宿主。

1. 尚未安装时，在插件中心安装并启用 BAAH 专项；已安装时直接启用。新建托管，选择 BAAH 主程序并绑定模拟器。也可点击「查找安装」，查找正在运行的 BAAH 或本机已有的 BAAH 快捷方式；仅在路径为空且候选唯一时自动填入，其他情况仍可手动选择。
2. 在账号页选择已有配置，或生成推荐配置。
3. 使用推荐配置时，请先在 BAAH 中核对区服和设备，再回到账号页选中保存的文件。

## 问题反馈

遇到问题或有功能建议，请前往 [AUTO-MAS 主仓 Issues](https://github.com/AUTO-MAS-Project/AUTO-MAS/issues) 反馈。

## 参与贡献

先阅读[插件开发与调试](https://doc.auto-mas.top/developer/plugins/fundamentals/develop.html)。插件源码位于 [src](https://github.com/AUTO-MAS-Project/auto-mas-plugin-script-baah/tree/main/src)，SDK 和第三方依赖见 [pyproject.toml](https://github.com/AUTO-MAS-Project/auto-mas-plugin-script-baah/blob/main/pyproject.toml)。历次更新见[更新日志](https://github.com/AUTO-MAS-Project/auto-mas-plugin-script-baah/blob/main/CHANGELOG.md)。

<details>
<summary>开发、测试与发布说明</summary>

### 发布

CI、演练和发布按插件声明的 `auto-mas-core` 依赖匹配主仓 SDK 标签。手动运行 `publish.yml` 可在 Windows 和 Linux 上严格验收，不会上传 PyPI。

默认分支推送和拉取请求都会构建 wheel 和源码包。维护者准备发版时，提升 `pyproject.toml` 版本并按下方说明收录更新日志；发版 PR 合并后再推送与版本一致的 `v<版本>` 标签。`publish.yml` 会校验包元数据，并通过 GitHub 的 `pypi` 环境将同一批构建产物上传至 PyPI。

</details>

## 关于

### 特别鸣谢

- 感谢 BAAH 开发者维护《蔚蓝档案》任务脚本及配置工具。

### 贡献者

感谢以下贡献者对本项目做出的贡献

<a href="https://github.com/AUTO-MAS-Project/auto-mas-plugin-script-baah/graphs/contributors">

  <img src="https://contrib.rocks/image?repo=AUTO-MAS-Project/auto-mas-plugin-script-baah" />

</a>

### Star History

[![仓库 Star 趋势](https://api.star-history.com/chart?repos=AUTO-MAS-Project/auto-mas-plugin-script-baah&type=date)](https://www.star-history.com/?repos=AUTO-MAS-Project/auto-mas-plugin-script-baah&type=date)

### 官方社区

欢迎加入 AUTO-MAS 项目组官方社群！

- QQ 交流群：[957750551](https://qm.qq.com/q/bd9fISNoME)
- QQ 开发者交流群：[1094208135](https://qm.qq.com/q/MJYbfjwScM)
- Telegram：[@AUTO_MAS_top](https://t.me/AUTO_MAS_top)

## 更新日志维护

日常改动按 [碎片规则](changelog.d/README.md) 提交，不直接改根日志。发版 PR 由维护者加 `release` 标签，提升版本后运行 `python scripts/changelog.py collect`，把新版本段和已收录碎片的删除一起提交。标签不会触发发布，现有发版方式不变。
