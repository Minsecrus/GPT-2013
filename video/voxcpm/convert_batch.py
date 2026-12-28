"""Export only the fixed-batch VoxCPM2 solver. Never replace the single-row IR."""
import argparse
import gc
import importlib.machinery
import sys
import types
from pathlib import Path

import numpy as np
from safetensors import safe_open

ROOT = Path(__file__).resolve().parents[1] / 'out' / 'tts-trial'
sys.path[:0] = [str(ROOT / 'ref'), str(ROOT / 'src-voxcpm/src')]
import voxcpm2_tts_helper as v


def decoder():
    # Same optional import workaround as the local OpenVINO conversion helper.
    if 'torchaudio' not in sys.modules:
        stub = types.ModuleType('torchaudio')
        stub.__spec__ = importlib.machinery.ModuleSpec('torchaudio', None)
        sys.modules['torchaudio'] = stub
    from voxcpm.model.voxcpm2 import VoxCPMConfig, VoxCPMLocDiTV2, UnifiedCFM
    src = ROOT / 'model/VoxCPM2'
    cfg = VoxCPMConfig.model_validate_json((src / 'config.json').read_text('utf8'))
    d = cfg.dit_config
    lm = cfg.lm_config.model_copy(deep=True, update=dict(
        hidden_size=d.hidden_dim, intermediate_size=d.ffn_dim,
        num_attention_heads=d.num_heads, num_hidden_layers=d.num_layers,
        kv_channels=d.kv_channels, vocab_size=0))
    net = UnifiedCFM(in_channels=cfg.feat_dim, cfm_params=d.cfm_config,
                     estimator=VoxCPMLocDiTV2(lm, in_channels=cfg.feat_dim),
                     mean_mode=d.dit_mean_mode)
    prefix = 'feat_decoder.'
    with safe_open(src / 'model.safetensors', framework='pt', device='cpu') as f:
        net.load_state_dict({k[len(prefix):]: f.get_tensor(k) for k in f.keys() if k.startswith(prefix)})
    return v.FusedSolverWrapper(net.float(), v.FUSED_SOLVER_CFG).eval(), cfg


def export(net, cfg, b, path):
    t = np.linspace(1, 0, v.FUSED_SOLVER_STEPS + 1, dtype=np.float32)
    t += np.cos(np.pi / 2 * t) - 1 + t
    noise = v.torch.randn(b, cfg.feat_dim, cfg.patch_size)
    example = (noise, v.torch.from_numpy(t), v.torch.randn(b, cfg.lm_config.hidden_size),
               v.torch.randn_like(noise))
    with v.torch.no_grad():
        graph = v.ov.convert_model(net, example_input=example,
                                  input=[v.ov.PartialShape(list(x.shape)) for x in example])
    for port, name in zip(graph.inputs, ['noise', 'schedule', 'conditioning', 'previous_features']):
        port.get_tensor().set_names({name})
    graph.outputs[0].get_tensor().set_names({'features'})
    assert list(graph.output().shape) == list(noise.shape)
    graph = v.nncf.compress_weights(graph, mode=v.nncf.CompressWeightsMode.INT8_SYM)
    v.ov.save_model(graph, path, compress_to_fp16=False)
    print('Exported', path, flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('sizes', type=int, nargs='+', choices=[2, 4, 8, 16])
    args = parser.parse_args()
    v.torch.set_num_threads(6)
    dest = ROOT / 'batch' / 'models'
    dest.mkdir(parents=True, exist_ok=True)
    model = None
    for size in args.sizes:
        path = dest / f'solver-b{size}.xml'
        if path.exists() and path.with_suffix('.bin').exists():
            continue
        if model is None:
            model, cfg = decoder()
        export(model, cfg, size, path)
        v.cleanup_torchscript_cache()
        gc.collect()
