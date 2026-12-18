"""Lower small, statically shaped quantized dense networks to RV32I custom-0."""
from dataclasses import dataclass
import json
from pathlib import Path
import struct

import numpy as np

from compiler.assembler import assemble


@dataclass
class Dense:
    weights: np.ndarray
    bias: np.ndarray
    shift: int
    relu: bool = True


def example(dims=(16, 32, 16, 8), batch=8):
    rng = np.random.default_rng(501)
    x = rng.integers(-96, 97, (batch, dims[0]), dtype=np.int8)
    layers = [Dense(rng.integers(-16, 17, (k, n), dtype=np.int8),
                    rng.integers(-1024, 1025, n, dtype=np.int32),
                    5, i < len(dims)-2)
              for i, (k, n) in enumerate(zip(dims, dims[1:]))]
    return x, layers


def reference(x, layers):
    outputs = []
    for layer in layers:
        # Modular reduction commutes with summation across K tiles.
        c = (x.astype(np.int64) @ layer.weights.astype(np.int64)).astype(np.int32)
        c = np.add(c, layer.bias, dtype=np.int32)
        if layer.relu:
            c = np.maximum(c, np.int32(0))
        x = np.clip(c >> layer.shift, -128, 127).astype(np.int8)
        outputs.append(x)
    return outputs


def tiles(a):
    m, n = a.shape
    padded = np.pad(a, ((0, -m % 8), (0, -n % 8)))
    return padded.reshape((m+7)//8, 8, (n+7)//8, 8).transpose(0, 2, 1, 3).tobytes()


def compile_mlp(x, layers, directory):
    if x.ndim != 2 or x.dtype != np.int8 or min(x.shape) < 1 or not layers:
        raise ValueError("expected nonempty INT8 matrix and at least one dense layer")
    batch, width = x.shape
    for layer in layers:
        w = layer.weights
        if (w.dtype != np.int8 or w.ndim != 2 or w.shape[0] != width or not w.shape[1]
                or layer.bias.dtype != np.int32 or layer.bias.shape != (w.shape[1],)
                or not isinstance(layer.shift, int) or not 0 <= layer.shift <= 31):
            raise ValueError("invalid dense shape, dtype or shift")
        width = w.shape[1]

    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    code = ["lui s0,0x50000"]
    regs = "A B C BIAS Q ACC SHIFT EXT LOCAL LEN".split()
    current = {}
    images, outputs = {}, []
    ext, local = 0x4000, 256  # reserve one reusable C accumulator at zero

    def allocate(name, size, data=None):
        nonlocal ext, local
        if ext + size > 65536 or local + size > 65536:
            raise ValueError("model exceeds demo RAM or scratchpad")
        images[name] = dict(address=ext, local=local, size=size)
        if data is not None:
            (directory/f"{name}.bin").write_bytes(data)
        pair = ext, local
        ext += size
        local += size
        return pair

    def set_reg(name, value):
        if current.get(name) == value:
            return
        current[name] = value
        high = (value+2048) >> 12
        if high:
            code.append(f"lui t0,{high}")
        code.append(f"addi t0,{'t0' if high else 'zero'},{value-(high << 12)}")
        code.append(f"sw t0,{4*regs.index(name)}(s0) # {name} = {value}")

    def dma(name, size, data=None):
        address, base = allocate(name, size, data)
        for field, value in zip(("EXT", "LOCAL", "LEN"), (address, base, size)):
            set_reg(field, value)
        code.append("dma_store" if data is None else "dma_load")
        return base

    def load(name, data):
        return dma(name, len(data), data)

    activations = load("input", tiles(x))
    set_reg("C", 0)
    rows = (batch+7)//8
    for i, layer in enumerate(layers):
        code.append(f"# Dense layer {i}")
        k, n = layer.weights.shape
        depth, cols = (k+7)//8, (n+7)//8
        weights = load(f"weights{i}", tiles(layer.weights))
        biases = load(f"bias{i}", np.pad(layer.bias, (0, -n % 8)).astype("<i4").tobytes())
        dest = local
        set_reg("SHIFT", layer.shift)
        for r in range(rows):
            for j in range(cols):
                for t in range(depth):
                    set_reg("A", activations + 64*(r*depth+t))
                    set_reg("B", weights + 64*(t*cols+j))
                    set_reg("ACC", int(t != 0))
                    code.append("matmul_tile")
                set_reg("BIAS", biases + 32*j)
                code.append("vec_add_bias")
                if layer.relu:
                    code.append("vec_relu")
                set_reg("Q", dest + 64*(r*cols+j))
                code.append("requant")
        name = f"output{i}"
        activations = dma(name, rows*cols*64)
        outputs.append(dict(name=name, shape=[batch, n], shift=layer.shift, relu=layer.relu))
        code.extend(["fence_acc", "acc_status a0", "bne a0,zero,error"])
    code.extend(["ebreak", "error: ecall"])
    source = "\n".join(code)+"\n"
    words = assemble(source)
    if len(words)*4 > 0x4000:
        raise ValueError("program overlaps tensor region")
    (directory/"program.s").write_text(source)
    (directory/"program.bin").write_bytes(struct.pack(f"<{len(words)}I", *words))
    (directory/"program.hex").write_text("".join(f"{w:08x}\n" for w in words))
    for i, tensor in enumerate(reference(x, layers)):
        (directory/f"expected{i}.bin").write_bytes(tensor.tobytes())
    manifest = dict(input_shape=list(x.shape), images=images, outputs=outputs,
                    program_bytes=4*len(words), scratchpad_bytes=local)
    (directory/"manifest.json").write_text(json.dumps(manifest, indent=2)+"\n")
    return manifest


if __name__ == "__main__":
    compile_mlp(*example(), "reports/mlp")
