"""Time ONNX CPU forward passes at the production patch size; extrapolate to s/tile (2704 patches)."""
import os, sys, time
import numpy as np, onnxruntime as ort
model, threads_list = sys.argv[1], [int(t) for t in sys.argv[2].split(",")]
x1 = np.random.default_rng(0).random((1, 16, 1536, 1536), dtype=np.float32)
for th in threads_list:
    so = ort.SessionOptions(); so.intra_op_num_threads = th; so.inter_op_num_threads = 1
    so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    s = ort.InferenceSession(model, so, providers=["CPUExecutionProvider"])
    for b in (1, 4):
        x = np.repeat(x1, b, 0); s.run(None, {"input": x})  # warmup
        n = 3; t = time.perf_counter()
        for _ in range(n): s.run(None, {"input": x})
        per = (time.perf_counter() - t) / n / b
        print(f"threads={th} batch={b} {per:.2f} s/patch -> {per*2704/3600:.1f} h/tile (1 job)", flush=True)
