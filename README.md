# Android Reverse Practice

安卓逆向 / 移动安全方向自学靶场练习记录。样本均为自建样本或公开教学靶场，仅用于安全学习研究，不涉及任何线上商业 App 的破解。

## 目录

### 01_timing-demo
自研 Java + Native 双层校验样本，完整走一遍「样本构建 → 加固 → 静态分析 → 内存脱壳 → 逻辑还原」闭环。
- 三处埋点确认初始化时序：init_array → JNI_OnLoad → Java 层；
- 自写 Frida / Python 脚本枚举内存段，匹配 DEX 魔数、按头部 file_size 截取、MD5 去重，还原业务校验逻辑；
- 产物与 frida-dexdump 结果比对一致；实测 ptrace(TRACEME) 在 Android 13 上返回 -1。

### 02_diva-dpt-shell
基于开源靶场 DIVA，使用 DPT-Shell 抽取壳自建加固样本，分析明文 DEX 落盘缺陷。
- 提取基线 DEX 做哈希与头部计数对账；
- 通过崩溃堆栈定位明文 DEX 写入 code_cache 的落盘路径，拉出明文载荷；
- 按类数/方法数对账（1791 个业务类 + 96 个壳注入垃圾类）排除壳自身 DEX；
- 输出匿名内存加载、缓冲区清零、日志脱敏等加固补强建议。
- `baseline_check.py`：提取基线 DEX，输出大小、sha256 与头部计数；
- `verify_dex.py`：校验脱壳产物魔数、包名特征与头部计数，和基线类数对账。

## 环境

- Pixel 4a 5G / Android 13，Magisk；
- 工具：Jadx、Apktool、Frida、IDA Pro、Ghidra、APKiD、DIE、ADB。

## 免责声明

本仓库所有内容仅用于安全技术学习与研究，所用样本均为自建样本或公开教学靶场，请勿用于未经授权的应用分析或破解。
