# 案例 B：自研 Demo 加固对抗与脱壳复盘（TimingDemo）

> 定位：移动安全/安卓逆向求职项目素材。全流程使用**自研 Demo**（本人原创样本），不涉及任何第三方商业应用。
> 时间：2026-12-06 ~ 2026-12-08
> 环境：Windows 10 + Android Studio（Rabbit 2 / 2026.2.2）+ Pixel 4a 5G（Android 13，arm64，Magisk root）

---

## 一、项目概述

### 目标
用最小可控样本，完整走一遍 **加固 → 静态分析壳结构 → 运行时脱壳 → 逻辑还原 → 反调试对抗** 的闭环，验证对 DEX 抽取壳的原理理解。

### 为什么不用现成靶机
现成 CTF 靶机（r2pay、UnCrackable 等）是别人设计的层层设防题，难点不可控、不体现自己的分析过程。自研样本的优势是：
- 每一行逻辑自己写的，加固前后对比一目了然
- 加固、脱壳、还原全流程可控、可复现
- 面试时能讲“我的校验函数被抽走了、我怎么还原出一致性”

### 工具链
| 工具 | 用途 |
|---|---|
| Android Studio + NDK + CMake | 编译自研样本（Java + native） |
| 问顶安全（asktopsec.com） | 免费加固平台 |
| jadx | 静态反编译 |
| frida / frida-server 16.7.19 | 动态注入、自研 dump |
| frida-dexdump | 工具法脱壳（对照） |
| apksigner（build-tools 36.0.0）| 重签名 |
| adb | 安装、日志、shell |

---

## 二、自研样本设计

包名 `com.demo.timing`，minSdk 24，targetSdk 37（实际装 Android 13 设备）。

### 2.1 Java 层（MainActivity.java）

```java
public class MainActivity extends AppCompatActivity {
    static {
        System.loadLibrary("timing");
        Log.i("TIMING", "Java static block executed");
    }
    // onCreate: 一个输入框 + 按钮 + 结果 TextView
    private boolean checkJava(String pin) {
        return "1234".equals(pin);          // ← 脱壳要还原的目标逻辑
    }
    public native boolean checkNative(String pin);
}
```

### 2.2 Native 层（native-lib.cpp）

```cpp
__attribute__((constructor))           // .init_array 段
void early_init() {
    LOGI("init_array executed");
    long ret = ptrace(PTRACE_TRACEME, 0, 0, 0);
    LOGI("ptrace(TRACEME) ret=%ld", ret);
    // 读 /proc/self/status 取 TracerPid
}
JNIEXPORT jint JNI_OnLoad(JavaVM* vm, void*) { LOGI("JNI_OnLoad executed"); return JNI_VERSION_1_6; }
```

### 2.3 预期时序（核心证据）

```
init_array executed        ← .so 加载即执行，早于 JNI_OnLoad
TracerPid=0
JNI_OnLoad executed
Java static block executed  ← Java 层最后
```

**结论**：`.init_array` → `JNI_OnLoad` → Java 层。加固把检测塞在 `init_array` 里，`frida -f` 注入时检测已经跑完。这是“为什么早检测难绕”的直接实证。

---

## 三、加固

- 平台：问顶安全 https://www.asktopsec.com/ （注册即用，无推荐码）
- 策略：**Dex加壳 + 无签名校验**
- 签名选项：**不签名**（拿回裸包后本地重签）

### 3.1 加固后重签名

```bash
apksigner.bat sign --ks D:\Android\keys\demo.jks \
  --ks-pass pass:123123 --key-pass pass:123123 \
  --out D:\Android\Projects\TimingDemo\signed\app-release-signed.apk \
  "D:\下载\app-release_enc_unsigned.apk"
```

- keystore：`D:\Android\keys\demo.jks`，alias `demo`，有效期 25 年
- 坑：输出目录必须先 `mkdir`，apksigner 不会自动建
- 坑：签名不一致会报 `INSTALL_FAILED_UPDATE_INCOMPATIBLE`，先 `adb uninstall` 旧包

---

## 四、静态分析（加固后）

### 4.1 Manifest 变化（壳结构核心证据）

```xml
android:name="com.f921b"                    ← Application 被替换成壳入口
android:appComponentFactory="com.d6cfd3"    ← AppComponentFactory 被替换
android:name="com.demo.timing.MainActivity" ← Activity 名保留，但类被抽走
```

### 4.2 jadx 反编译结果

- `com.demo.timing` 下类全变成 `ae36` / `d6cfd3` / `f1d8e3` / `f921b` 等短名
- **搜 `timing` = 0 结果**：真实 `MainActivity` 不在静态 dex 里
- 点开 `com.f921b`：`onCreate` 显示 **`Method not decompiled`**，`attachBaseContext` 里有 `super.attachBaseContext()` + 静态引用赋值，控制流被混淆

**判定：抽取壳（DEX 抽取 + 运行时解密还原）**

### 4.3 面试可用的判断依据（三条）
1. Manifest 里 `Application` 和 `appComponentFactory` 都被替换成第三方类
2. 真实方法 jadx 反编译失败（`Method not decompiled`）
3. `attachBaseContext` 里有壳的初始化逻辑

---

## 五、脱壳

### 5.1 工具法（frida-dexdump，对照用）

```bash
frida-dexdump -U -f com.demo.timing -d
```

- 输出：`found 58 dex`，合并后 `classes.dex` 约 3.8MB
- 现象：输出目录名被伪装成 **`com.google.android.apps.wellbeing`**（壳改了 `/proc/self/cmdline` 进程名，反分析手段）
- 结果：jadx 打开后完整还原 `MainActivity`、`checkJava`

### 5.2 自研 dump（原理版，核心成果）

**原理一句话**：壳解密后的真实 DEX 以 `dex\n0xx` 开头存在于进程内存，扫内存 + 读头部 `file_size` 截取即可还原。

`dump_dex.js`：

```js
function scan() {
  var count = 0;
  var ranges = Process.enumerateRanges('r--').concat(Process.enumerateRanges('rw-'));
  ranges.forEach(function (r) {
    try {
      Memory.scan(r.base, r.size, '64 65 78 0a 30 33 ?? 00', {
        onMatch: function (addr) {
          try {
            var size = addr.add(0x20).readU32();   // DEX 头部 file_size @0x20
            if (size > 0x70 && size < 0x4000000) {
              send({ addr: addr.toString(), size: size }, addr.readByteArray(size));
              count++;
            }
          } catch (e) {}
        },
        onError: function () {}
      });
    } catch (e) {}
  });
  console.log('[+] scanned, matched ' + count);
}
Java.perform(function () { setTimeout(scan, 3000); });
```

`dump_dex.py`：

```python
import frida, sys, hashlib

def on_msg(msg, data):
    if msg['type'] == 'send':
        p = msg['payload']
        name = 'dump_%s_%d.dex' % (p['addr'].replace('0x', ''), p['size'])
        open(name, 'wb').write(data)
        print('[+]', name, p['size'], hashlib.md5(data).hexdigest())

device = frida.get_usb_device(timeout=10)
pid = device.spawn(['com.demo.timing'])    # 必须 device.spawn，不能用 frida.spawn()
session = device.attach(pid)
script = session.create_script(open('dump_dex.js', encoding='utf-8').read())
script.on('message', on_msg)
script.load()
device.resume(pid)
sys.stdin.read()
```

### 5.3 关键坑（专项记录）

| 现象 | 根因 | 解法 |
|---|---|---|
| `matched 0` | 魔数写死 `035`，Android 13 是 `039` | 版本位改用 `??` 通配 |
| 扫不到 | 3 秒太早，壳未解密完 | 延时加到 5~8 秒 |
| `ExecutableNotFoundError` | `frida.spawn()` 是 legacy API，只认可执行文件 | 改 `device.spawn()` |
| 32 个文件大量重复 | ART 对同一 dex 多次 mmap | 按 md5 去重 |
| 无法写 `/sdcard` | App 进程无存储权限 | `send()` 回传 PC 写文件 |
| 同一 dex 出现 2 次同 md5 | 内存多次映射 | 属正常现象，去重即可 |

### 5.4 还原结果

- 唯一业务 dex：`3925476 bytes`，`md5=1f514f2988d01ee2096ec19a859ab835`，与 frida-dexdump 导出的 `classes.dex` 一致
- jadx 打开后完整还原：

```java
private boolean checkJava(String str) {
    return "1234".equals(str);          // 与源码完全一致
}
```

**闭环完成：加固 → 静态不可见 → 运行时 dump → 逻辑还原一致。**

---

## 六、反调试实验（Android 13 特性）

在 `init_array` 中加 `ptrace(PTRACE_TRACEME)` 自附加，实测：

```
init_array executed
ptrace(TRACEME) ret=-1     ← 失败
TracerPid=0
JNI_OnLoad executed
Java static block executed
```

### 结论（重要实战认知）
1. **Android 10+ 的 seccomp + SELinux 让非 debuggable 应用的 `ptrace(TRACEME)` 返回 EPERM**，ptrace 类反调试在 Android 13 上基本失效。
2. `frida -f`（spawn）能挂上：注入发生在 TRACEME 执行之前，防不住。
3. 真正有效的检测应改为**特征检测**：扫 `/proc/self/maps` 找 `frida` / `gum` / `xposed` / `riru`，能抓 spawn 注入（agent so 在 `init_array` 执行时已在 maps 中）。

### 对应的绕过方向（后续可做）
- Hook `fopen` / `strstr`，过滤 maps 中 frida 相关行
- 改名 frida-agent so
- Zygote 前置注入，抢在 `init_array` 之前

---

## 七、证据链清单（截图归档）

建议统一放 `D:\Android\Projects\TimingDemo\evidence\`：

1. `01_原包_jadx_代码可见.png`
2. `02_加固后_jadx_MethodNotDecompiled.png`
3. `03_加固后_manifest_壳类替换.png`
4. `04_frida-dexdump_58dex输出.png`
5. `05_自研dump_扫描结果与md5.png`
6. `06_还原_MainActivity_checkJava.png`
7. `07_ptrace_TRACEME_ret-1.png`

配套文件：`app-release.apk`（原包）、`app-release-signed.apk`（加固包）、`dump_dex.js`、`dump_dex.py`、`dump_766e300c_3925476.dex`。

---

## 八、面试话术

### 项目一句话
> 自研 Android 样本，用 Dex 抽取壳加固后，通过分析 Manifest 壳结构、自写 Frida 脚本扫描内存还原 DEX，完整还原业务逻辑；并实测了 ptrace 类反调试在 Android 13 失效的边界。

### 追问：你怎么判断是抽取壳
> Manifest 里 Application 和 appComponentFactory 都被替换成第三方类；真实方法 jadx 反编译失败；`attachBaseContext` 有壳初始化逻辑。

### 追问：你怎么脱的壳（重点）
> 壳解密后的真实 DEX 以 `dex\n0xx` 开头存在于进程内存。我枚举内存段、匹配 DEX 魔数、读取头部 `file_size` 字段截取完整字节，按 md5 去重，最终还原出原始 MainActivity。没有直接用现成工具，是为了验证对 DEX 格式和内存映射的理解。

### 追问：为什么 frida -f 能挂上
> spawn 注入发生在进程创建后、App 代码执行前，早于 `.init_array` 里的反调试；而 `ptrace(TRACEME)` 在 Android 13 上返回 EPERM，本身失效。

### 追问：怎么防
> 检测要前移或改特征检测：扫 maps 找 frida/gum 特征、检测端口、线程名，而不是只靠 ptrace。

---

## 九、合规边界

- 样本为本人自研 Demo，代码、加固、脱壳全程自行完成
- 不涉及任何第三方商业应用的破解、传播、牟利
- 学习性质复刻，不存档样本、不外传、不用于侵权用途
- 加固平台使用官方免费额度，遵守平台服务条款

---

## 十、下一步可扩展

1. **绕过实现**：hook `fopen`/`strstr` 过滤 maps、改名 agent so，验证特征检测可被绕
2. **多壳对比**：爱加密 / 腾讯乐固 / 问顶，同一样本对比壳特征、脱壳难度、检测强度
3. **SO 层对抗**：自写 `ptrace` + maps + 端口多检测组合，跑 Zygote 前置注入绕过
4. **整理成博客**：CSDN/看雪/先知社区，标题可用「自研 Demo 加固脱壳全流程：从壳识别到内存 DEX 还原」

---

> 文档生成时间：2026-12-08
> 用途：个人学习复盘 + 求职项目素材
