# External CPU Profiling Specification: cpu-profile/1.0

## Policy ID
`cpu-profile/1.0`

## Scope and Status
This document defines a **measurement protocol** for external CPU inference
profiling of line recognition, layout, reading-order, and table models. It is
not an executable benchmark harness: OCR-Foundry owns synthesis, dataset
packaging, and offline scoring, and currently contains **no profiled model
run**, no ONNX Runtime dependency, and no measured latency or memory results.

A parameter count alone (for example, a ~1M-parameter target) is **not** a
latency, memory, or accuracy result. Full-page layout overhead, dynamic input
widths, preprocessing, and decoding must be measured explicitly alongside model
inference.

## Required Environment and Runtime Metadata
Every external CPU profiling report claiming compliance with `cpu-profile/1.0`
must record all of the following fields:

| Category | Required Field | Details |
| --- | --- | --- |
| **Hardware & OS** | `processor_model` | Exact CPU model string, physical core count, and microarchitecture/ISA features used (e.g., AVX2, AVX-512, NEON). |
| **Hardware & OS** | `os_kernel` | Operating system release and kernel version (`uname -srm` or equivalent). |
| **Hardware & OS** | `scaling_governor` | Active CPU frequency scaling governor (e.g., `performance`, `powersave`, `schedutil`) and turbo/boost state if controlled. |
| **Hardware & OS** | `core_affinity` | CPU pinning / affinity mask (`taskset`, `numactl`, or cgroup CPU quota) used during the run. |
| **Runtime** | `onnxruntime_version` | Exact ONNX Runtime package/build version (plus any relevant native extension version such as `fintech_ocr_rs`, if invoked). |
| **Runtime** | `execution_provider` | Execution provider pinned for the run (must record `CPUExecutionProvider` for CPU claims). |
| **Runtime** | `intra_op_num_threads` | Configured ONNX Runtime intra-op thread count (`SessionOptions.intra_op_num_threads`). |
| **Runtime** | `inter_op_num_threads` | Configured ONNX Runtime inter-op thread count (`SessionOptions.inter_op_num_threads`). |
| **Runtime** | `graph_optimization_level` | ONNX Runtime `GraphOptimizationLevel` (e.g., `ORT_DISABLE_ALL`, `ORT_ENABLE_BASIC`, `ORT_ENABLE_EXTENDED`, `ORT_ENABLE_ALL`). |
| **Model** | `opset` | ONNX opset version(s) of the exported graph. |
| **Model** | `model_sha256` | Lowercase hex SHA-256 checksum of the exact ONNX/model artifact profiled. |
| **Model** | `precision` | Numeric precision of the profiled weights/activations (`FP32` or `INT8`, noting quantization scheme if `INT8`). |
| **Model** | `parameter_count` | Total parameter count (and serialized model size in bytes); must be paired with measured accuracy (FP32/INT8) and runtime metrics rather than treated as a proxy for speed or RSS. |

## Required Workload and Run Parameters
Record all workload geometry and iteration controls alongside the hardware and
runtime metadata:

- **Warmup count:** Number of unmeasured warmup iterations executed before
  starting the timer.
- **Timed iteration count:** Number of timed iterations / samples aggregated
  into summary percentiles.
- **Batch size:** Exact inference batch size (distinguish `batch_size = 1`
  single-line latency from batched throughput).
- **Input height and width distribution:** Exact input tensor height(s) (fixed
  or bucketed) and measured input width distribution (min, p50, p95, max, and
  padding/bucketing rule) because dynamic widths materially change CPU latency.

## Timing Scope Split
Never report an unlabeled timing number. Every latency table must explicitly
separate timing scope into four distinct measurements:

1. **Preprocessing:** Image decode/resize/normalization/padding up to tensor
   handoff.
2. **Inference:** `InferenceSession.run` (or equivalent model forward pass) over
   prepared tensors.
3. **Decode:** CTC/attention/post-processing decoding (including lexicon/beam
   search or layout post-processing, if any) from model logits to final output.
4. **Full pipeline:** End-to-end wall time per line or per full page (including
   layout detection/reading order/table stages when evaluating full-page
   pipelines).

## Required Summary Metrics
For each reported timing scope, thread configuration, and precision (`FP32`,
`INT8`):

- **p50 latency** (median, in milliseconds)
- **p95 latency** (95th percentile, in milliseconds)
- **Peak RSS** (process maximum resident set size in MiB/bytes observed during
  the timed run)
- **Parameter count** (paired with accuracy metrics under the same precision and
  preprocessing settings)

## Non-Claims
- **No profiled run in repository:** OCR-Foundry does not bundle ONNX Runtime
  models, checkpoints, or measured CPU latency/RSS results.
- **Parameter count is not performance:** A ~1M-parameter model guarantees
  neither CPU latency targets nor memory/accuracy suitability; architectural
  ops, dynamic-width behavior, thread contention, and full-page layout overhead
  can dominate runtime.
