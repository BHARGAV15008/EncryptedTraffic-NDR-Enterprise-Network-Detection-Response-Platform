"""
ONNX / TorchScript Runtime Optimizer for Existing Trained Checkpoints.

Wraps existing trained PyTorch checkpoints (modelRegistry/bestModels/*.pth or
outputs/checkpoints/model_000.pt) into TorchScript or ONNX Runtime sessions for
low-latency batch/stream inference WITHOUT modifying model architectures or weights.
Also attaches non-invasive forward hooks to extract Multi-Head Attention weights.
"""

from __future__ import annotations

import logging
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

try:
    import torch
    from models.architectures.architectureService.architectureService import ArchitectureService
    TORCH_AVAILABLE = True
except ImportError:
    torch = None  # type: ignore
    ArchitectureService = None  # type: ignore
    TORCH_AVAILABLE = False

logger = logging.getLogger(__name__)


class RuntimeOptimizer:
    """
    Loads an existing trained .pth/.pt checkpoint and optimizes it for
    high-throughput inference via TorchScript or ONNX Runtime.
    """

    def __init__(
        self,
        checkpoint_path: Optional[str] = None,
        model_type: str = "cnn_bilstm_attention",
        backend: str = "torchscript",  # torchscript | onnx | eager
        device: str = "auto",
    ) -> None:
        self.checkpoint_path = self._resolve_checkpoint(checkpoint_path)
        self.model_type = model_type
        self.backend = backend.lower()
        self.device = (
            torch.device("cuda" if (device == "auto" and torch.cuda.is_available()) else ("cpu" if device == "auto" else device))
            if TORCH_AVAILABLE
            else "cpu"
        )
        self.arch_service = ArchitectureService() if TORCH_AVAILABLE else None
        self.pytorch_model = None
        self.ts_model = None
        self.ort_session = None
        self.ort_input_name: Optional[str] = None
        self.input_features: int = 20
        self.seq_len: int = 10
        self._last_attention_weights: Optional[List[float]] = None

    @staticmethod
    def _resolve_checkpoint(explicit_path: Optional[str]) -> Optional[Path]:
        if explicit_path and Path(explicit_path).exists():
            return Path(explicit_path)
        root = Path(__file__).resolve().parent.parent.parent
        candidates = sorted((root / "modelRegistry" / "bestModels").glob("*.pt*")) + sorted(
            (root / "outputs" / "checkpoints").glob("*.pt*")
        )
        return candidates[0] if candidates else None

    def load_and_optimize(self) -> bool:
        """Load existing checkpoint and compile to TorchScript or ONNX if requested."""
        if not TORCH_AVAILABLE:
            logger.warning("PyTorch not installed; RuntimeOptimizer running in passthrough mode.")
            return False
        if self.checkpoint_path is None or not self.checkpoint_path.exists():
            logger.warning("No existing .pt/.pth checkpoint found; RuntimeOptimizer in passthrough mode.")
            return False

        try:
            checkpoint = torch.load(self.checkpoint_path, map_location=self.device, weights_only=False)
            model_cfg = checkpoint.get("model_config") or checkpoint.get("config", {}).get("model", {})
            self.input_features = int(model_cfg.get("inputFeatures", model_cfg.get("input_dim", 20)))
            self.seq_len = int(model_cfg.get("seqLen", model_cfg.get("seq_len", 10)))

            wrapper = self.arch_service.buildModel(modelType=self.model_type, config=model_cfg)
            self.pytorch_model = wrapper._model if hasattr(wrapper, "_model") else wrapper

            state_dict = checkpoint.get("model_state_dict", checkpoint)
            self.pytorch_model.load_state_dict(state_dict, strict=False)
            self.pytorch_model.to(self.device)
            self.pytorch_model.eval()
            self._register_attention_hook()

            dummy = torch.randn(1, self.seq_len, self.input_features, device=self.device)
            if self.backend == "onnx":
                self._export_onnx(dummy)
            elif self.backend == "torchscript":
                self._export_torchscript(dummy)

            logger.info(
                f"RuntimeOptimizer loaded {self.checkpoint_path.name} "
                f"(backend={self.backend}, device={self.device})"
            )
            return True
        except Exception as exc:
            logger.warning(f"Checkpoint optimization fallback ({exc}); eager/heuristic mode active")
            return False

    def _register_attention_hook(self) -> None:
        """Non-invasively capture Multi-Head / Temporal Attention weights via forward hook."""
        if self.pytorch_model is None:
            return
        for name, mod in self.pytorch_model.named_modules():
            if "attention" in name.lower() and isinstance(mod, (torch.nn.MultiheadAttention, torch.nn.Sequential)):
                def _hook(_module, _inp, output):
                    try:
                        tensor = output[1] if isinstance(output, tuple) and len(output) > 1 and output[1] is not None else (
                            output[0] if isinstance(output, tuple) else output
                        )
                        if isinstance(tensor, torch.Tensor):
                            flat = tensor.detach().mean(dim=0).flatten()[:16].cpu().tolist()
                            self._last_attention_weights = [round(float(x), 4) for x in flat]
                    except Exception:
                        pass
                mod.register_forward_hook(_hook)
                break

    def _export_torchscript(self, dummy: torch.Tensor) -> None:
        try:
            with torch.no_grad():
                self.ts_model = torch.jit.trace(self.pytorch_model, dummy, check_trace=False)
                self.ts_model = torch.jit.optimize_for_inference(self.ts_model)
        except Exception as exc:
            logger.warning(f"TorchScript trace skipped ({exc}); using eager PyTorch")
            self.ts_model = None

    def _export_onnx(self, dummy: torch.Tensor) -> None:
        try:
            import onnxruntime as ort
            onnx_path = self.checkpoint_path.with_suffix(".onnx")
            if not onnx_path.exists():
                torch.onnx.export(
                    self.pytorch_model,
                    dummy,
                    str(onnx_path),
                    input_names=["input"],
                    output_names=["logits"],
                    dynamic_axes={"input": {0: "batch"}, "logits": {0: "batch"}},
                    opset_version=14,
                )
            self.ort_session = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
            self.ort_input_name = self.ort_session.get_inputs()[0].name
        except Exception as exc:
            logger.warning(f"ONNX export/session skipped ({exc}); falling back to TorchScript")
            self._export_torchscript(dummy)

    def predict_batch(self, features: np.ndarray) -> Tuple[np.ndarray, float, Optional[List[float]]]:
        """
        Run low-latency inference on a feature batch.
        Returns (probabilities, latency_ms, attention_weights).
        """
        t0 = time.perf_counter()
        if self.pytorch_model is None:
            raise RuntimeError("No loaded PyTorch model in RuntimeOptimizer")

        arr = np.asarray(features, dtype=np.float32)
        if arr.ndim == 2:
            # Align feature dimension and expand to (batch, seq_len, features)
            if arr.shape[1] < self.input_features:
                pad = np.zeros((arr.shape[0], self.input_features - arr.shape[1]), dtype=np.float32)
                arr = np.hstack([arr, pad])
            elif arr.shape[1] > self.input_features:
                arr = arr[:, :self.input_features]
            arr = np.repeat(arr[:, np.newaxis, :], self.seq_len, axis=1)

        if self.ort_session is not None and self.ort_input_name:
            logits = self.ort_session.run(None, {self.ort_input_name: arr})[0]
            exp = np.exp(logits - np.max(logits, axis=1, keepdims=True))
            probs = exp / np.sum(exp, axis=1, keepdims=True)
        else:
            tensor = torch.from_numpy(arr).to(self.device)
            with torch.no_grad():
                if self.ts_model is not None:
                    logits = self.ts_model(tensor)
                else:
                    logits = self.pytorch_model(tensor)
                probs = torch.softmax(logits, dim=1).cpu().numpy()

        latency_ms = (time.perf_counter() - t0) * 1000.0
        return probs, latency_ms, self._last_attention_weights
