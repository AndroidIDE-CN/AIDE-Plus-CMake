# AIDE-Plus-CMake

[English](README.md)

从 Kitware CMake 官方源码为 **aarch64 Android** 构建，并把 Ninja 放在同一个包中。
供 AIDE+ 接入的安装目录见 [`index.json`](index.json)，首批发布验证见 [RESULTS.md](RESULTS.md)。

## 包与运行环境

每个资产名为 `cmake-<版本>-aarch64-linux-android.tar.xz`，只含一个顶层目录 `cmake-<版本>/`，安装结构是
`bin/cmake`、`bin/ctest`、`bin/cpack`、`bin/ninja`、文档、许可证和 `NOTICE-ANDROID.txt`。AIDE+ 安装到
`android-sdk/cmake/<版本>`。索引额外的 `ninja` 字段记录所带 Ninja 版本。

可执行文件是 arm64 Android **动态 PIE**，由官方 Android NDK r27d 按 API 26 构建。解释器为
`/system/bin/linker64`；C++ 运行库与可选 OpenSSL 静态链接，所以动态依赖限于 Android 系统库。`api26.c`
提供较新 bionic API 的可选兼容入口。Ninja 1.13 的未修改源码调用 Android 8 尚无的 `posix_spawn`；打包
时保留其管道、信号和进程组语义，改用 `fork`/`exec` 和 `/system/bin/sh`。不使用 glibc 或静态宿主程序，
因此无需 glibc rootfs，可由 PRoot、uProot 或 Android linker 直接启动。

## 来源与验证

- **CMake**：固定到 `Kitware/CMake` 官方稳定版 Release 与源码标签。打包器下载该 Release 的
  `cmake-<版本>-SHA-256.txt`，按完整文件名唯一匹配并在解压前核对源码 SHA-256。
- **Ninja 1.13.2**：固定到 `ninja-build/ninja` 官方发布标签和提交；核对标签指向的提交，并校验下载的源码归档 SHA-256。
- **NDK r27d / 27.3.13750724**：固定 Google `repository2-3.xml` 发布的 SHA-1，且检查 `source.properties` 中的确切版本。
- **OpenSSL 3.5.10** 从 CMake 3.18 系列起使用，固定官方源码 Release 与 GitHub SHA-256。为兼容旧版
  curl 和 libarchive，3.6–3.17 系列统一关闭内置 HTTPS 下载。需要 HTTPS 的项目请选择 3.18 或更新版。
  API 26 缺少 `iconv`，新版 libarchive 使用无 `iconv` 的实现，旧字符集的文件名转码能力有限。

发布前用 `readelf` 检查包内全部 ELF：AArch64 ELF64、PIE、Android linker、动态库依赖均在允许范围、无
RPATH/RUNPATH，所有导入符号都能在 NDK API-26 stubs 中解析。归档只有一个顶层目录；路径、权限、uid/gid
和时间戳规范化。连续生成两次，SHA-256 必须相同。

arm64 冒烟在固定摘要的 aarch64 `termux/termux-docker` 用户态运行，不用 glibc 发行版。依次检查 `cmake`、
`ctest`、`cpack` 和 Ninja 版本；用包内 Ninja 配置一个实际 CMake 工程，检查运行时
`CMAKE_HOST_SYSTEM_NAME`，然后构建一个会启动 `/system/bin/sh` 并执行 `cmake -E copy` 的自定义目标。只运行
`--version` 不算发布冒烟。

CMake 4.1.2 对比 Homu 解包目录有 3,913 个普通文件；它的 CMake 四个可执行文件与文档保持安装布局，本包另加
`NOTICE-ANDROID.txt` 与组件许可证副本。Homu 工具树中仅多了
`share/cmake-4.1/Modules/Internal/CPack/.gitattributes` 和
`share/cmake-4.1/Templates/.gitattributes` 两个 Git 元数据文件，并非运行时输入。四个可执行文件由本仓库
重新编译，未从 Homu 复制。可复现比较办法与宿主名结果见 [`docs/research.md`](docs/research.md)。

本仓库脚本和文档使用 MIT 许可。每个包附带上游许可证及 NOTICE。调研 HomuHomu833 CMake 包和脚本仅作为
实现思路参考；没有复制其脚本、补丁或构建产物。

## 索引与 AIDE+ 接入

稳定地址：<https://raw.githubusercontent.com/AndroidIDE-CN/AIDE-Plus-CMake/main/index.json>。它由该仓库所有
公开 Release 重新生成，记录上游和包的摘要/大小、archiveRoot、`minApi`、预发布状态、来源、打包提交/日期与
Ninja 版本，CMake 按版本从新到旧排序。索引条目沿用 `ToolchainPackage` 字段，并包在共用索引规格要求的
`format` / `repository` / `packages` 外层中。AIDE+ 直接读取远端索引，新增版本无需更新 App。
每个 CMake 包的 `companions` 都是空数组，Ninja 随包安装。生成索引时也为早期 Release 补齐这个字段。

`ToolchainInstaller` 已要求 `bin/cmake` 和 `bin/ninja`，安装到 `android-sdk/cmake/<版本>`；它也会改写 **NDK
自带的** CMake 工具链文件，让其在 Android 上选用 `linux-aarch64` host-tag 目录。本包不需修改安装器布局。
`CmakeToolchainSelection` 已为旧项目配置 CMake 4 策略版本。

### 宿主系统名兼容

Homu 3.6.0、3.10.2 实测报告 `CMAKE_HOST_SYSTEM_NAME=Linux`，3.18.1、3.22.1 和 4.1.2 报告 `Android`。
Kitware 从 [3.17.0](https://github.com/Kitware/CMake/blob/v3.17.0/Source/cmStateSnapshot.cxx) 起检测
`__ANDROID__`，旧版从 `uname` 取得 Linux。冒烟要求 3.6–3.16 报告 `Linux`，3.17 起报告 `Android`。
如果上游以后改变行为，冒烟将阻止发布，需要先核对 AIDE+ 的宿主处理逻辑。

## 发布

`release.yml` 只在手动运行时（Actions 页 → release → Run workflow，不设定时任务）读取 Kitware 的全部公开正式 Release 和 Google SDK 的
[`repository2-3.xml`](https://dl.google.com/android/repository/repository2-3.xml)，按以下规则取并集。

- 4.x 和更高主版本收录所有正式版，包括 `.0` 和每个补丁，不含 rc、预发布版和草稿。
- 3.x 从 3.6 起，每个次版本取补丁号最大的正式版。旧分支有新补丁时自动加入，已发布的旧包继续保留。
- 加上 SDK 的 `cmake` 包和 `repository.json` 中 `initial` 的补充版本。去掉 SDK 第四段构建号，
  `3.6.4111459` 对应 `3.6.0`。仅构建能匹配到 Kitware 正式源码的版本。

去掉已发布、`skip` 和暂不可重试的版本，按数字版本从新到旧每轮最多 20 个，最多并行 8 个，同版本互斥。
积压由之后的手动运行接续。新主版本默认沿用最新配方。各版本独立通过 ELF、可复现归档和 arm64 冒烟检查后
才发布。即使部分失败或队列为空，仍从全部公开 Release 重建索引。`ci.yml` 和推送索引前都运行索引校验，
发现无效字段、重复条目或重建时缺少既有包会阻止更新。

### 失败处理和手动操作

[`failed.json`](failed.json) 记录失败次数、UTC 时间、原因、运行与作业链接。首次失败后至少等 24 小时，
在之后的手动运行中最多再试两次。累计 3 次失败后标为 `manual` 并自动开
[`build-failure` 工单](https://github.com/AndroidIDE-CN/AIDE-Plus-CMake/issues?q=label%3Abuild-failure)。
同版后续失败追加评论，成功发布后清除失败记录并关闭工单。永久跳过时在 `repository.json` 的 `skip`
中以版本为键，写明具体原因和失败运行链接。

查看作业日志并将修复合入 `main` 后，在 Actions → release → Run workflow 操作，或运行以下命令。

```sh
gh workflow run release.yml --ref main                         # 正常补齐
gh workflow run release.yml --ref main -f version=3.17.5       # 指定未发布版本，包括 manual
gh workflow run release.yml --ref main -f retry_failed=true    # 本轮发现允许提前重试，仍跳过 manual
gh workflow run release.yml --ref main -f version=3.17.5 -f force=true  # 原标签替换本仓库已有资产
```

工作流顶层权限为空。构建与冒烟只读，只有发布与索引任务申请 `contents: write`，索引任务用 `actions: read`
读取失败作业。仅工单任务申请 `issues: write`。第三方 Actions 固定到提交 SHA。

## 本机构建

需要 Ubuntu 24.04、Python 3.12+、CMake、Ninja、curl、unzip、xz-utils、make、`readelf` 和 Android NDK。使用
本机 NDK：

```sh
python3 -m unittest discover -s tests -v
python3 -m packager check
python3 -m packager plan
python3 -m packager build 4.1.2 --ndk /path/to/android-ndk-r27d --jobs 4 --out out
```

在原生 arm64 Docker 主机上检查构建产物：

```sh
python3 -m packager verify 4.1.2 --out out
python3 -m packager smoke 4.1.2 --out out
```

## 许可

打包器使用 [MIT 许可](LICENSE)。各上游组件的版权/许可文本随包放在 `licenses/`，并由
`NOTICE-ANDROID.txt` 引用。
