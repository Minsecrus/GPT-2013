"""Batched inference on the local OpenVINO VoxCPM2 conversion, with independent KV rows."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'out/tts-trial/ref'))
import voxcpm2_tts_helper as v


class BatchModel(v.OVVoxCPM2Model):
    def __init__(self, root, batch):
        self.root, self.batch = root, batch
        self.references = {}
        self.beams = np.arange(batch, dtype=np.int32)
        self.schedule = np.linspace(1, 0, v.FUSED_SOLVER_STEPS+1, dtype=np.float32)
        self.schedule += np.cos(np.pi/2*self.schedule) - 1 + self.schedule
        super().__init__(str(root / 'ov'), device='GPU', cache_dir=str(root / 'cache'))

    def _load_models(self):
        b = self.batch
        opts = dict(PERFORMANCE_HINT='LATENCY', NUM_STREAMS='1', INFERENCE_PRECISION_HINT='f16')

        def compile_ir(name, shapes=None, **kw):
            graph = self.model_dir / name
            if shapes:
                graph = v.core.read_model(graph)
                graph.reshape(shapes)
            return v.core.compile_model(graph, self.device, {**opts, **kw})

        self._embed_tokens = compile_ir(v.EMBED_TOKENS_NAME)
        self._feat_encoder = compile_ir(v.FEAT_ENCODER_NAME)
        self._vae_enc = compile_ir(v.AUDIO_VAE_ENCODER_NAME, INFERENCE_PRECISION_HINT='f32')
        self._vae_dynamic_request = compile_ir(v.AUDIO_VAE_DECODER_NAME).create_infer_request()
        self._vae_requests = {}
        self.vae16 = compile_ir(v.AUDIO_VAE_DECODER_NAME, {
            'latent': [b, self.feat_dim, 4*self.patch_size], 'sr_idx': [b]}).create_infer_request()
        self._decode_heads = compile_ir(v.DECODE_HEADS_NAME, {
            k: [b, self.hidden_size] for k in ('lm_hidden', 'res_hidden')})
        self.solver = compile_ir(self.root / f'batch/models/solver-b{b}.xml').create_infer_request()
        self._base_lm = compile_ir(v.BASE_LM_NAME).create_infer_request()
        self._residual_lm = compile_ir(v.RESIDUAL_LM_NAME).create_infer_request()

    def encode_wav(self, wav_path, padding_mode='right'):
        key = (wav_path, padding_mode)
        if key not in self.references:
            self.references[key] = super().encode_wav(*key).copy()
        return self.references[key]

    def _stateful_inputs(self, inputs_embeds, attention_mask, position_ids):
        return dict(inputs_embeds=np.ascontiguousarray(inputs_embeds, dtype=np.float32),
                    attention_mask=attention_mask, position_ids=position_ids, beam_idx=self.beams)

    def encode_features(self, features):
        # Local encoder treats each P x D patch independently, flattening B*T internally.
        b, t, p, d = features.shape
        out = self._feat_encoder({'audio_features': features.reshape(1, b*t, p, d)})[0]
        return out.reshape(b, t, self.hidden_size)

    def generate_rows(self, rows):
        b, p, d = self.batch, self.patch_size, self.feat_dim
        n = len(rows)
        if not 0 < n <= b:
            raise ValueError(f'Expected 1..{b} rows, received {n}')
        jobs = rows + [rows[-1]]*(b-n)
        seq = [self._build_sequence(r['text'], **r['kw']) for r in jobs]
        lengths = np.array([s[0].shape[1] for s in seq])
        width = int(lengths.max())
        # Left pad. RoPE and causal-mask positions in this export use absolute columns.
        def stack(k):
            out = np.zeros((b, width, *seq[0][k].shape[2:]), seq[0][k].dtype)
            for j, s in enumerate(seq):
                out[j, -lengths[j]:] = s[k][0]
            return out

        ids, tm, features, am = map(stack, range(4))
        mask = np.asarray(tm + am, dtype=np.int64)
        tm, am = [x[..., None].astype(np.float32) for x in (tm, am)]
        pos = np.tile(np.arange(width, dtype=np.int64), (b, 1))
        feat = self.encode_features(features)
        combined = self._embed_tokens({'input_ids': ids})[0]*tm + feat*am
        self._base_lm.reset_state()
        self._residual_lm.reset_state()
        raw, fsq = self._infer_stateful(self._base_lm, combined, mask, pos, 2)
        enc = raw*tm + fsq*am
        fusion = np.concatenate((enc, feat*am), axis=-1)
        lm = enc[:, -1]
        res = self._infer_stateful(self._residual_lm, fusion, mask, pos)[0][:, -1]

        history = np.zeros((b, 4, p, d), np.float32)
        context = []
        for j in range(b):
            at = np.flatnonzero(am[j, :, 0])[-3:] if am[j, -1, 0] else []
            context.append(len(at))
            if len(at):
                history[j, -len(at):] = features[j, at]
        cond = features[:, -1].transpose(0, 2, 1).copy()
        # Each row gets the same noise stream it would get alone, independent of its neighbors.
        rngs = [np.random.RandomState(r['seed']) for r in jobs]
        active = np.arange(b) < n
        limits = np.array([r['limit'] for r in jobs])
        audio = [[] for _ in rows]
        sr_idx = np.tile(self._sr_idx, b)
        samples = p*self.decode_chunk_size
        masks = np.pad(mask, ((0, 0), (0, int(max(limits)))), constant_values=1)
        for i in range(int(max(limits))):
            heads = self._decode_heads({'lm_hidden': lm, 'res_hidden': res})
            noise = np.stack([rng.randn(d, p) for rng in rngs]).astype(np.float32)
            self.solver.infer(dict(noise=noise, schedule=self.schedule,
                                   conditioning=heads[0], previous_features=cond))
            cond = self.solver.get_output_tensor(0).data.copy()
            history[:, :-1] = history[:, 1:].copy()
            history[:, -1] = cond.transpose(0, 2, 1)
            curr = self.encode_features(history[:, -1:])
            latent = history.transpose(0, 3, 1, 2).reshape(b, d, -1)
            full = i + min(context) >= 3
            if full:
                self.vae16.start_async(dict(latent=latent, sr_idx=sr_idx))
            done = ((i > 2) & (heads[1].argmax(axis=1) == 1)) | (i+1 >= limits)
            more = (active & ~done).any()
            if more:
                attn = np.ascontiguousarray(masks[:, :width+i+1])
                pos = np.full((b, 1), width+i, dtype=np.int64)
                self._base_lm.start_async(self._stateful_inputs(curr, attn, pos))
            if full:
                self.vae16.wait()
                decoded = self.vae16.get_output_tensor(0).data
            for j in np.flatnonzero(active):
                if full:
                    patch = decoded[j, 0, -samples:].copy()
                else:
                    # For actors the first windows have no transcript-guided audio prefix.
                    k = min(4, context[j]+i+1)*p
                    patch = self.decode_latent(latent[j:j+1, :, -k:])[0, 0, -samples:]
                audio[j].append(patch)
            active &= ~done
            if not more:
                break
            self._base_lm.wait()
            lm = self._base_lm.get_output_tensor(1).data[:, 0, :].copy()
            fusion = np.concatenate((lm[:, None], curr), axis=-1)
            res = self._infer_stateful(self._residual_lm, fusion, attn, pos)[0][:, 0]
        return [np.concatenate(chunks) for chunks in audio]
