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
- **OpenSSL 3.5.10**（本批 3.18.1 起）：官方源码 Release 与固定 GitHub SHA-256。3.6.0 和 3.10.2
  内置的旧版 curl 不兼容此 OpenSSL，不启用内置 HTTPS 下载；需要 HTTPS 时请选择较新的 CMake。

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
`format` / `repository` / `packages` 外层中。当前 AIDE+ `ToolchainCatalog` 读取内置 `catalog.json` 的 JSON
数组，因此远端适配器需取这里的 `packages` 数组（或加远端索引封装），不能把整个对象直接传给 Gson。已有
相同 ID 或安装目录的旧 CMake 项必须替换而不是并列追加；与其他来源版本重合时要协调 ID 和 `directoryName`，
确保目录唯一并通过 `ToolchainCatalog` 的 ID 唯一性检查。

`ToolchainInstaller` 已要求 `bin/cmake` 和 `bin/ninja`，安装到 `android-sdk/cmake/<版本>`；它也会改写 **NDK
自带的** CMake 工具链文件，让其在 Android 上选用 `linux-aarch64` host-tag 目录。本包不需修改安装器布局。
`CmakeToolchainSelection` 已为旧项目配置 CMake 4 策略版本。替换旧来源前先验证目录合并与安装。

### 宿主系统名兼容

用 Homu 3.6.0、3.10.2、3.18.1、3.22.1 和 4.1.2 的真实可执行文件配置工程：3.18 之前报告
`CMAKE_HOST_SYSTEM_NAME=Linux`，3.18 开始报告 `Android`。新版 CMake 源码增加 Android 宿主检测；旧版从
`uname` 取得 Linux。本仓库按 CMake 原有版本行为构建与冒烟。尤其 4.1.2 包运行时报告 `Android`，和 Homu
4.1.2 一致，不需 AIDE+ 改宿主识别。若上游未来版本改变结果，arm64 冒烟会在发布前失败；应显式处理 AIDE+
宿主逻辑，不能悄悄改写 CMake 的报告值。

## 发布

`ci.yml` 运行单测和索引检查。[4.1.2 首次发布](https://github.com/AndroidIDE-CN/AIDE-Plus-CMake/actions/runs/49297875107)
验证通过后，`release.yml` 每天 03:17 UTC 检查 Kitware 正式版（含旧分支补丁版，不含预览版）。每次最多
20 个版本，并行上限 8，同版本互斥。每个版本独立通过 arm64 冒烟才发布，个别失败不阻止其他版本入库。
最后从全部公开 Release 重建索引，即使本轮没有新包也能修复索引。手动运行可指定 `version`，留空自动补齐；
仅在指定版本且 `force=true` 时重打已发布版本。确认无法构建的版本在 `repository.json` 的 `skip` 中记录原因。

工作流顶层权限为空；构建与冒烟只读，只有 Release 和索引更新 job 申请 `contents: write`。第三方 Actions
固定到提交 SHA。仅允许替换本仓库自有 Release 的资产，不改动其他仓库的 Release。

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
