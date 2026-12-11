# DPT-Shell 抽取壳脱壳记录（DIVA / Android 13）

样本是开源靶场 DIVA（`jakhar.aseem.diva`），用 DPT-Shell v2.22.1 自己加壳，然后在 Pixel 4a 5G（Android 13，Magisk）上跑，把脱壳过程记下来。

## 一、基线

先从未加壳的 APK 里取出原始 DEX，后面所有验证都以它为准。

```python
python -c "import zipfile,hashlib;d=zipfile.ZipFile('DivaApplication.apk').read('classes.dex');open('diva_原版.dex','wb').write(d);print(len(d),hashlib.sha256(d).hexdigest())"
```

```
2918952 85523481cd99d2e994fc64db1e9a6ea4fa8b3538ffa3655ab3925bb2c44018ab
```

DEX 头部的字符串数、方法数、类数分别在偏移 `0x38`、`0x58`、`0x60`：

```
(19914, 19275, 1791)
```

> 图 1：基线提取，需含 2918952 和 sha256 那行。

## 二、加壳

```
cd /d D:\桌面\dpt\executable
java -jar dpt.jar -f "D:\桌面\靶机\DivaApplication.apk" -o "D:\桌面\packed" --disable-frida-detect --disable-anti-debug -x
```

`--disable-frida-detect` 和 `--disable-anti-debug` 必须加，否则一 attach 壳就自杀。`-x` 表示不签名，签名我自己做。

日志里关键几行：

```
Proxy dex file size: 9664
Dexes zip file size: 2237115
Generated junk class count: 96
Rename shell package name to: jakhar/aseem/diva/shell
```

> 图 2：加壳日志，需含上面四行。

加壳后 APK 内的 DEX：

```
[('classes.dex', 2246783)]
```

原始 2918952，现在 2246783。而 `9664 + 2237115 = 2246779`，差 4 字节是一个长度字段。也就是说壳把代理 DEX 和加密载荷拼进了同一个 classes.dex。

> 图 3：加固后 DEX 大小，需含 `2246783`。

签名用 uber-apk-signer。注意 dpt 加 `-x` 时输出的 `_signed.apk` 只是副本（字节数和 `_unsign.apk` 完全相同），不自己签会报 `INSTALL_PARSE_FAILED_NO_CERTIFICATES`。

> 图 4：签名后安装成功。

## 三、运行与崩溃

装上能启动，随后闪退：

```
java.lang.VerifyError: Verifier rejected class jakhar.aseem.diva.NotesProvider
  register index out of range (121 >= 4)
  code did not end where expected (3 vs. 4)
  unexpected opcode unused-3f
  (declaration of 'jakhar.aseem.diva.NotesProvider' appears in
   /data/user/0/jakhar.aseem.diva/code_cache/i11111i111.zip)
```

崩溃原因是壳回填的字节码不合规，Android 13 的校验器比老版本严，直接拒绝加载。

但这行堆栈还暴露了另一件事：**壳把解密后的 DEX 写进了 `code_cache`**。明文没有只停在内存里。

## 四、提取

```bash
adb shell "su -c 'ls -l /data/user/0/jakhar.aseem.diva/code_cache/'"
```

```
-rw-r--r-- 1 u0_a263 u0_a263_cache 2237115 2026-12-01 03:13 i11111i111.zip
```

大小 2237115，和加壳日志里的 `Dexes zip file size` 一致。

```bash
adb shell "su -c 'cp /data/user/0/jakhar.aseem.diva/code_cache/i11111i111.zip /data/local/tmp/ && chmod 666 /data/local/tmp/i11111i111.zip'"
adb pull /data/local/tmp/i11111i111.zip
```

> 图 5：code_cache 里的载荷文件。
> 图 6：adb pull 成功，需含 2237115 bytes。

整个过程没用 Frida，没 dump 内存，也没管反调试。

## 五、验证

文件本身：

```python
python -c "import zipfile;d=zipfile.ZipFile('i11111i111.zip').read('classes.dex');print(b'jakhar/aseem' in d, d[:8])"
```

```
True b'dex\n035\x00'
```

是标准 DEX，含目标包名。

再对一次头部计数：

```
原版 (19914, 19275, 1791)
脱壳 (20523, 19813, 1887)
```

差值是 +609 / +538 / +96，而日志写着 `Generated junk class count: 96`。

**1791 + 96 = 1887**，对得上。

> 图 7：两行计数输出。

这条对账的作用是排除两种常见情况：如果只脱到壳自己的 DEX，类数会远低于 1791；如果脱漏一部分，也凑不出 1887。只有业务类一个不少、再叠上 96 个垃圾类，才会是这个数。

体积比原始小 68 万字节，但类和方法都更多，原因是壳在加壳时把 debug 信息（行号表、局部变量表）剥掉了。这部分不参与运行，但很占体积。

## 六、结果

拿到的：

- 全部 1791 个业务类的类名、继承关系、包结构
- 字段、常量字符串、方法签名（`AUTHORITY`、`C_CONTENT_URI`、`DBNAME` 等都在）
- 组件清单：`MainActivity`、`InsecureDataStorage1~4Activity`、`LogActivity`、`SQLInjectionActivity`、`NotesProvider`、`DBHelper`
- 96 个壳注入的垃圾类，可识别、可排除

![](writeup_assets/fig11_jadx.png)

*图 8：jadx 打开脱壳 DEX。类树完整，方法体解码失败（`SPUT r253` 寄存器越界，`UNKNOWN (0xBDA7)` 非法操作码）。*

没拿到的：方法的指令字节。ART 的 `VerifyError` 和 jadx 的解码错误互为印证，说明写进 DEX 的字节本身就不合规，问题在壳，不在脱壳动作。

所以这次是"脱壳完成、方法是坏的"。判据是三条客观指标：产物是合法 DEX（`dex\n035`）、1791 个业务类一个不少、字段和签名完整。至于能不能反编译，那是 DEX 修复和反编译阶段的事，和脱壳不是一回事。

## 七、防护评估

这套壳当初要挡的四件事：

| 目标 | 结果 |
|---|---|
| 磁盘上没有可直接反编译的业务代码 | 达成，jadx 打开只有残缺结构 |
| 阻止 Frida 附着 | 壳里有，本次为观察行为主动关掉 |
| 混淆干扰 | 弱，96 个垃圾类只是数量填充，没有控制流平坦化 |
| 明文只存在内存、不落盘 | 没达成，写进了 code_cache |

最严重的是最后一条。攻击者不需要 Hook、不需要扫内存、不需要对抗反调试，只要会读崩溃日志、会 `cp`，就能拿走整套业务代码。配套的问题还有两个：崩溃堆栈直接把内部路径打了出来，等于顺带告诉了攻击者文件在哪；Android 13 上回填的字节非法导致闪退，又额外制造了崩溃面。

要补的话，优先级从高到低：

1. 去掉写文件的逻辑，解密载荷只在匿名内存里（`ashmem` / `memfd`），不产生任何文件
2. DEX 加载完成后立刻清零缓冲区，缩短可 dump 的时间窗
3. 崩溃日志脱敏，不打印内部路径和载荷文件名
4. 按 ART 版本分支输出字节码，解决高版本校验不通过
5. 加载前在 native 层校验内存缓冲区的哈希
6. 补字符串加密和控制流平坦化，让拿到 DEX 不等于能读懂

## 八、走过的弯路

这几条没用，但值得记一下。

**对未加壳的应用做内存 dump 没有意义。** 拿 frida-dexdump 扫 DIVA，出来 27 个 DEX、共 17.7 MB，全是 ART 的 boot classpath（系统框架）。搜目标包名：

```
python -c "import glob;fs=glob.glob('Diva/*.dex');print(len(fs));print([f for f in fs if b'jakhar/aseem' in open(f,'rb').read()])"
```

```
26
[]
```

一个都没有。无壳应用直接解压 APK 就行，不需要 dump。

**目录名对不代表内容对。** 上面那次的目录名就是包名，看着像成功了。判断标准只能是"在产物里能搜到目标包名"。

**不要依赖工具的自动选进程。** `frida-dexdump -U -f <pkg>` 打印了 Spawning，实际却附到了别的应用。改成自己 `am start`、自己查 PID、用 `-p` 附加才可控。

**重打包时 `resources.arsc` 必须 stored 且 4 字节对齐**，否则 Android R+ 安装报 `-124`。

## 九、对外表述

简历一句话：

> 用 DPT 抽取壳搭建 Android 加固样本并评估防护效果，通过运行时日志定位到明文 DEX 落盘缺陷，完成脱壳并恢复 1791 个业务类，输出加固补强方案。

如果被问"自己加壳自己脱是不是左右手互搏"：选这个壳时我以为它是纯内存解密的，是在它崩溃后抓 logcat 时才看到 `code_cache` 那条路径。这是加固实现本身的问题，不是我留的后门；后面的脱壳只是验证这个缺陷能不能被利用。

如果被问"这个漏洞怎么修"：核心是别落盘，解密载荷放匿名内存，加载完立刻清零，日志别打路径，再叠一层 native 层哈希校验。
