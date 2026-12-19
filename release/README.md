# 预编译版 / Prebuilt binaries

**`llama-rocm-gfx1031-win64.zip` (94.4 MB)**

AMD RX 6700 XT (gfx1031) 在 Windows 上可直接运行的 llama.cpp ROCm 后端。
解压即用，不需要编译，不需要装 MSVC / ROCm SDK。

Built `llama-server.exe` + `ggml-hip.dll` for **AMD RX 6700 XT (gfx1031)** on Windows x64.
Self-contained: the ROCm 10.2 runtime and the gfx1031 Tensile kernels are bundled.

---

## 来源 / Build info

| 项目 | 值 |
|---|---|
| llama.cpp | master (2026-12-19) |
| ggml | 1.3.0 |
| ROCm SDK | TheRock 10.4.0a20261218 (HIP 7.19) |
| 目标架构 | gfx1030 / gfx1031 / gfx1032 |
| 编译器 | AMD clang 24.0.0git (MSVC mode) |
| 构建参数 | `-DGGML_HIP=ON -DGPU_TARGETS=gfx1031 -DLLAMA_CURL=OFF` |

---

## 使用方法 / Usage

### 1. 解压

```powershell
Expand-Archive llama-rocm-gfx1031-win64.zip -DestinationPath C:\llama-rocm
```

### 2. 启动

```powershell
cd C:\llama-rocm

# 让程序找到同目录的 DLL（PowerShell 默认不搜当前目录）
$env:PATH = "$PWD;$env:PATH"

.\llama-server.exe `
  -m "你的模型\Qwen4-35B-A3B-UD-IQ2_XXS-00001-of-00002.gguf" `
  --host 127.0.0.1 --port 8099 `
  -ngl 999 -c 8192 -fa on --jinja `
  -lm mmap -lzm on `
  -ncmoe 12 `
  --no-warmup
```

**关键参数 `-ncmoe 12`**：这是 RX 6700 XT + IQ2_XXS 的最优值。
不设的话只有 5 tok/s，设对了 38 tok/s。换量化要重新扫，见主 README。

### 3. 验证

```powershell
.\llama-server.exe --list-devices
# 应该输出: ROCm0: AMD Radeon RX 6700 XT (12272 MiB, ...)
```

---

## 已测试环境 / Tested on

| 项目 | 值 |
|---|---|
| GPU | AMD Radeon RX 6700 XT 12GB (gfx1031) |
| CPU | AMD Ryzen 9 5900X |
| RAM | 32 GB DDR4-2666 |
| OS | Windows 11 |
| AMD 驱动 | 32.0.21045.5002 |

**实测结果**：8K 上下文 38.1 tok/s，512K 上下文上限。

---

## 已知限制 / Known limits

1. **仅 Windows x64 + gfx1030/1031/1032**。其他卡请自己编译。
2. **不是官方构建**。遇到问题请在本仓库提 issue，不要报告给 llama.cpp 上游。
3. **KV cache 量化只支持这几种**：`q4_0-q4_0`, `q8_0-q8_0`, `f16-f16`, `bf16-bf16`, `f8_e4m3-f8_e4m3`。
   这是编译时的 FlashAttention 量化组合，不影响模型权重量化。
4. **RDNA2 无矩阵核心**，性能天花板比 RX 7000/9000 低。这是硬件限制。

---

## 文件清单 / Contents

```
llama-server.exe          主程序
ggml-hip.dll              HIP 后端（含 gfx1031 编译内核，100 MB）
ggml-cpu.dll  ggml-base.dll  ggml.dll  llama.dll
llama-common.dll  llama-server-impl.dll  mtmd.dll
amdhip64_7.dll            HIP 运行时
amd_comgr.dll             COMGR（代码对象处理）
rocm_kpack.dll            kernel pack 加载
rocblas.dll  hipblas.dll  rocsolver.dll
libhipblaslt.dll  libtensilelite-host.dll  origami.dll
hiprtc0719.dll  hiprtc-builtins0719.dll
rocblas/library/          gfx1030/1031/1032 的 Tensile 内核（142 个文件）
```

---

## 校验 / Checksum

```powershell
Get-FileHash llama-rocm-gfx1031-win64.zip -Algorithm SHA256
```

SHA256: `f6e18c63d0f49eb8bc584c32ea6252804b909f640bb9da5602ed829f03bf5f01`

---

## 想自己编译？/ Build it yourself

见仓库根目录的 [`BUILD.md`](../BUILD.md)。

一句话总结：**必须从源码编译**，官方预编译的 ROCm 包在 gfx1031 上会崩（`0xC0000005`）。

---

## 许可 / License

本构建遵循 llama.cpp 的 MIT 许可。
捆绑的 ROCm 组件遵循各自许可（见 AMD ROCm 仓库）。

