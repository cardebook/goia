"""Add optional inference-time mixed excitation to five-voice source-filter fork."""
import importlib.util
from pathlib import Path
spec=importlib.util.find_spec("tiny_voca")
p=Path(spec.origin).parent/"model.py"
s=p.read_text()
old="""            wave = (self._shape(pulses, harmonic_response, c.synth_fft, c.synth_hop, self.synth_window)
                    + self._shape(noise * audible, noise_response, c.noise_fft, c.noise_hop, self.noise_window))"""
new="""            strength = float(getattr(self, "abl_share", 0.0))
            if strength == 0.0:
                harmonic = self._shape(pulses, harmonic_response, c.synth_fft, c.synth_hop, self.synth_window)
            else:
                freq = torch.linspace(0, c.sample_rate / 2, c.synth_fft // 2 + 1, device=hidden.device)
                share = (((freq - 1000.) / 500.).clamp(0., 1.) * strength)[None, None, :]
                # A second deterministic excitation, decorrelated by reversing the original stream.
                pos = torch.arange(samples, device=hidden.device)[None, :]
                independent = noise.gather(1, (lengths[:, None] * c.hop - 1 - pos).clamp_min(0)) * audible
                harmonic = (self._shape(pulses, harmonic_response * (1-share).sqrt(), c.synth_fft, c.synth_hop, self.synth_window)
                            + self._shape(independent, harmonic_response * share.sqrt(), c.synth_fft, c.synth_hop, self.synth_window))
            wave = harmonic + self._shape(noise * audible, noise_response, c.noise_fft, c.noise_hop, self.noise_window)"""
assert s.count(old)==1,"upstream changed; refuse to patch"
p.write_text(s.replace(old,new),encoding="utf-8")
print("Optional source-filter mixed excitation installed; zero strength preserves baseline.")
