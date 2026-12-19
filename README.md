# Qwen4-35B-A3B on RX 6700 XT (12GB) — 实测数据

AMD Radeon RX 6700 XT (gfx1031, 12GB) + Ryzen 9 5900X + 32GB DDR4 上跑 Qwen4-35B-A3B 的完整实测。

**结论先行：35-39 tok/s，512K 上下文上限。网上说的 "100+ tok/s" 不适用于这张卡。**

---

---

## 预编译版（免编译）

**:package: [release/llama-rocm-gfx1031-win64.zip](release/llama-rocm-gfx1031-win64.zip) (94.4 MB)**

RX 6700 XT 上可直接运行的 llama.cpp ROCm 后端，含完整运行时和 gfx1031 内核。
解压即用，不需要 MSVC、不需要 ROCm SDK、不需要编译。

SHA256: `f6e18c63d0f49eb8bc584c32ea6252804b909f640bb9da5602ed829f03bf5f01`

详细说明见 [release/README.md](release/README.md)。

## 硬件

| 部件 | 型号 | 规格 |
|---|---|---|
| GPU | AMD Radeon RX 6700 XT | gfx1031, 12GB, RDNA2, PCIe 4.0 |
| CPU | AMD Ryzen 9 5900X | 12C/24T |
| RAM | DDR4 | 32GB @ 2666MHz |
| OS | Windows 11 | |

---

## 核心结论

### 速度上限

| 场景 | 速度 |
|---|---|
| **峰值（8K 上下文）** | **38.1 tok/s** |
| 1% low（流畅度） | 18.37 tok/s |
| prefill（25K 输入） | 177 tok/s |
| 最长停顿 | 76ms |

### 上下文上限：512K

| 上下文 | 速度 | 状态 |
|---|---|---|
| 4096 | 35.91 | ✅ |
| **8192** | **38.1** | ✅ 峰值 |
| 16384 | 33.66 | ✅ |
| 32768 | 20.68 | ✅ |
| 131072 | 20.93 | ✅ |
| **524288** | **15.88** | ✅ **上限** |
| 786432 | — | ❌ `cudaMalloc failed`（缺 3840 MiB） |
| 1048576 | — | ❌ `cudaMalloc failed`（缺 20480 MiB） |

### 量化选择：Q2 是甜点

| 量化 | 主分片 | 最优 `-ncmoe` | 速度 | 磁盘 |
|---|---|---|---|---|
| **IQ2_XXS** | 11.06 GB | **12** | **36-38** | 21.79 GB |
| IQ4_XS | 19.11 GB | 26 | 21.91 | 29.84 GB |

**Q4 慢 40%，多占 8GB。** 12GB 卡上 Q2 明显更划算。

---

## 为什么网上说 100+ tok/s，这里只有 35

**三个原因，都是真的差别：**

### ① 那些数字来自 NVIDIA + 定制引擎

| 来源 | 速度 | 条件 |
|---|---|---|
| RTX 4060 8GB | 100.7 tok/s | Strata 定制引擎 + 投机解码 |
| RTX 5060 Laptop | 189.3 t/s | Strata + Basalt，**单题峰值**非常态 |
| RTX 3070 Ti 8GB | 80+ tok/s | Zinc（Zig 写的专用引擎） |
| **RX 6700 XT 12GB** | **70 tok/s** | EMEANS 定制引擎 + LAD |
| **RX 6700 XT 12GB** | **2.4 tok/s** | 同一引擎的另一份实测 |

**RDNA2 在 Windows 上的 HIP 支持很弱**，同一张卡同一个引擎，能差 30 倍。

### ② 官方 llama.cpp 的 ROCm 包根本跑不起来

下载 `llama-b13412-bin-win-rocm-10.0-x64.zip`，`--list-devices` 返回 `(none)`。

补上 missing DLL 后能识别设备，但**一分配显存就崩溃**：
```
ggml_backend_cuda_device_get_memory: cudaMemGetInfo failed (invalid argument)
exit code 0xC0000005 (access violation)
```

**必须自己编译**，见下一节。

### ③ "8G 就能跑"省略了关键前提

Unsloth 官方的硬件表是 **RAM + VRAM 合计**，不是显存需求：

| 量化 | RAM+VRAM 合计 |
|---|---|
| 2-bit | 12-16 GB |
| 3-bit | 17-19 GB |
| 4-bit | 21-25 GB |

而且**默认参数下只有 5 tok/s**（详见下节）。

---

## `-ncmoe` 是生死线：5 → 38 tok/s

这是最重要的发现。**默认配置只能跑 5 tok/s，改一个参数变 7 倍。**

### IQ2_XXS 的完整扫描

| `-ncmoe` | 显存 | tok/s | 说明 |
|---|---|---|---|
| 无（全上卡） | 15670 MiB | **5.01** | 显存塞爆 |
| 0 | — | 13.23 | |
| 8 | — | 21.51 | |
| 10 | — | 21.76 | |
| **12** | **7494 MiB** | **36-38** | ← **峰值** |
| 14 | — | 34.94 | |
| 16 | — | 32.08 | |
| 20 | — | 29.67 | |
| 26 | — | 26.12 | |
| 30 | — | 17.95 | |

### 原理

Qwen4-35B-A3B 是 MoE，40 层，每层 256 个专家。

- **全上卡**：专家全塞进 12GB，显存被压到只剩 210 MiB，溢出到内存后反复搬运 → **5 tok/s**
- **`-ncmoe 12`**：前 12 层专家放 CPU，后 28 层在卡上。**CPU 用 24 线程并行算，避开显存带宽瓶颈** → **38 tok/s**

**这是 CPU+GPU 异构并行，不是"GPU 没用上"。**

实测分工（用任务管理器数）：

| `-ncmoe` | CPU 占用 | GPU 引擎 |
|---|---|---|
| 0 | 0.4 核 | 97.3% |
| **12** | **12.2 核** | **67%** |
| 30 | 12.4 核 | 52% |

**纯 GPU（ncmoe 0）12 tok/s，纯 CPU（-ngl 0）9 tok/s，协同 38 tok/s。**

---

## 试过但无效的方案（别浪费时间）

### ① 专家缓存（`--moe-cache-mib`）全输给层分割

| 配置 | tok/s |
|---|---|
| **`-ncmoe 12`** | **35.15** |
| `-cmoe --moe-cache-mib 4000` | 31.72 |
| `--moe-cache-fit` 自动 | 29.55 |
| `-ncmoe 2 --moe-cache-mib 3000` | 14.51 |

**原因**：静态层分割没有搬运开销，动态缓存的 PCIe 传输成本盖过了命中收益。

12GB 卡上缓存只能放 1030 MiB（全模型需 10240 个专家槽位），命中率太低。

### ② `--moe-cache-fit` 的判断是二元的

源码 `common/common.cpp` 里的逻辑：

```cpp
if (模型装得下) {
    // 全上卡，不用缓存
} else {
    // 全塞 CPU + 小缓存
}
```

**没有"部分上卡 + 缓存"这个选项。** 改 `--fit-target`（默认 1024 MiB）能让它判定"装得下"，但结果就是全上卡 → 13 tok/s。

### ③ MTP 投机解码是负优化

| 配置 | tok/s |
|---|---|
| 无 MTP | **36.42** |
| MTP draft=2 | 24.83 |
| MTP draft=3 | 21.15 |

Vulkan 和 ROCm 后端都是同样结果。

### ④ 其他参数都是噪声

| 参数 | 结果 |
|---|---|
| `-t 8/12/16` | 38.25 / 39.37 / 39.43 |
| `-b 2048 -ub 512` | 39.71 |
| `-ub 256` | 39.73 |
| `-fa off` | **34.62**（必须开 FA） |

---

## 自己编译 ROCm 版（唯一可行路径）

官方二进制跑不了，必须从源码编译。完整步骤见 [`BUILD.md`](BUILD.md)。

简短版：
```powershell
# 1. 下载 TheRock SDK（gfx1031 支持的 nightly）
#    https://nightly.repo.amd.com/rocm/whl-next/
#    需要: rocm-sdk-core, rocm-sdk-devel, rocm-sdk-libraries, rocm-sdk-device-gfx1031

# 2. 装 MSVC + Windows SDK（VS Build Tools，免管理员）

# 3. 编译（C 和 C++ 必须都用 clang，不能混 MSVC）
cmake -S llama.cpp -B build -G Ninja `
  -DGGML_HIP=ON -DGPU_TARGETS=gfx1031 `
  -DCMAKE_C_COMPILER=<rocm>/lib/llvm/bin/clang.exe `
  -DCMAKE_CXX_COMPILER=<rocm>/lib/llvm/bin/clang++.exe `
  -DCMAKE_C_FLAGS=--rocm-device-lib-path=<rocm>/lib/llvm/amdgcn/bitcode `
  -DCMAKE_CXX_FLAGS=--rocm-device-lib-path=<rocm>/lib/llvm/amdgcn/bitcode
cmake --build build --target llama-server --parallel 12
```

**编译出的 ROCm 版 vs 预编译 Vulkan 版**：

| | Vulkan（下载即用） | ROCm（自编译） |
|---|---|---|
| 峰值速度 | 34.37 | **36.42** |
| **加载时间** | 38s | **10s** |
| 512K 上下文 | ❌ 崩溃 | ✅ 能跑 |

---

## 模型能力实测

### 智力测试 12/12 全对

每道题跑 3 次全部正确：

| 题 | 答案 |
|---|---|
| 计数 1-1000 含 1 | 272 |
| 等比级数（分数） | 2047/1024 |
| 递推数列 a10 | 19 |
| 质数计数 | 25 |
| 3×3 行列式 | 41 |
| 水仙花数 | 5 |
| 平方非立方 | 310 |
| 质数和 | 1060 |
| 握手次数 | 78 |
| 2^100 位数 | 31 |
| 说谎者谜题 | 乙 |

### MMLU-Pro 实测：79.00%

200 题（seed=42，零样本）：

| 学科 | 正确率 |
|---|---|
| 计算机科学 | **100%** (10/10) |
| 健康 | 87.5% |
| 数学 | 84.2% |
| 商业 / 心理学 | 84.6% |
| 化学 | 78.6% |
| 物理 | 77.3% |
| 工程 | 73.7% |
| **法律** | **58.3%** ← 最弱 |

**注意**：这是零样本 + IQ2_XXS 2-bit 量化。官方榜是 5-shot CoT + 全精度，不能直接比。第三方估算 MMLU-Pro 84.5%，**这里低 5.5 个百分点，属于量化和测试方式的正常损失。**

### 已知短板
- **法律/历史/哲学弱**（58-71%），需要大量背景知识
- **长上下文下"自信地错"**：社区反馈和官方 FrontierCode 低分一致

---

## 512K 上下文时的机器占用

| | 512K | 8K（对照） |
|---|---|---|
| llama-server 内存 | 18.03 GB | 8.47 GB |
| **系统空闲内存** | **1 GB / 32GB** | 15.1 GB |
| 推理时 CPU 占用 | 55-60%（偶发 99.5%） | 91% 空闲 |

**512K 时机器基本不能干别的。日常用 8192。**

---

## 启动命令

```powershell
# 环境（ROCm 版需要）
$env:PATH = "<rocm>/_rocm_sdk_devel/bin;<rocm>/_rocm_sdk_libraries/bin;<rocm>/_rocm_sdk_core/bin;<rocm>/_rocm_sdk_core/lib/llvm/bin;$env:PATH"
$env:HIP_PATH = "<rocm>/_rocm_sdk_core"

llama-server.exe `
  -m Qwen4-35B-A3B-UD-IQ2_XXS-00001-of-00002.gguf `
  --host 127.0.0.1 --port 8099 `
  -ngl 999 -c 8192 -fa on --jinja `
  -lm mmap -lzm on `
  -ncmoe 12 `
  --no-warmup
```

**只需要主分片（`-00001-of-00002.gguf`），engram 表会自动找第二个分片。**

---

## 脚本

| 文件 | 用途 |
|---|---|
| [`scripts/bench-qwen4.ps1`](scripts/bench-qwen4.ps1) | `-ncmoe` 扫描测速 |
| [`scripts/measure_1pct_low.py`](scripts/measure_1pct_low.py) | 1% low 延迟分布 |
| [`scripts/mmlu-pro-eval.py`](scripts/mmlu-pro-eval.py) | MMLU-Pro 自动化评测 |
| [`scripts/limit-scan.ps1`](scripts/limit-scan.ps1) | 上下文上限扫描 |
| [`scripts/load-test-512k.ps1`](scripts/load-test-512k.ps1) | 资源占用测量 |
| [`scripts/intelligence-test.py`](scripts/intelligence-test.py) | 12 题智力测试（程序化判分） |
| [`scripts/fit-target-test.ps1`](scripts/fit-target-test.ps1) | fit-target 实验 |
| [`scripts/moe-cache-test.ps1`](scripts/moe-cache-test.ps1) | 专家缓存对比 |

---

## 数据来源

- Unsloth 官方量化表：https://unsloth.ai/docs/models/qwen4
- TheRock GPU 支持：https://github.com/ROCm/TheRock/blob/main/SUPPORTED_GPUS.md
- Qwen4 官方 benchmark：https://huggingface.co/Qwen/Qwen4-35B-A3B
- Artificial Analysis：https://artificialanalysis.ai/models/qwen4-35b-a3b
- MMLU-Pro 数据集：https://huggingface.co/datasets/TIGER-Lab/MMLU-Pro

## 许可

实测数据和脚本：MIT
Qwen4 模型：Apache 2.0（阿里）

