"""Game / system audio -> controller feedback.

Two outputs:
  haptic : the filtered audio is played on channels 3+4 of the DualSense's own sound device.
           Those channels drive the voice-coil actuators (real haptics, like on a PS5). USB only.
  rumble : the loudness of the low and mid band drives the classic rumble motors.
           Works over USB and Bluetooth.

Audio is captured with WASAPI loopback from the default playback device (PyAudioWPatch).
"""

import collections
import logging
import threading

import numpy as np
from .i18n import N_, t

log = logging.getLogger(__name__)

RATE = 48000
BLOCK = 480                     # 10 ms


def _sos(kind, freqs, fs=RATE):
    from scipy.signal import butter
    return butter(2, freqs, btype=kind, fs=fs, output="sos")


class _Filter:
    def __init__(self, sos):
        from scipy.signal import sosfilt_zi
        self.sos = sos
        self.zi = sosfilt_zi(sos) * 0.0

    def __call__(self, x):
        from scipy.signal import sosfilt
        y, self.zi = sosfilt(self.sos, x, zi=self.zi)
        return y


class Envelope:
    """Fast attack, slower release: feels punchy without buzzing."""

    def __init__(self, attack=0.6, release=0.12):
        self.attack, self.release, self.value = attack, release, 0.0

    def __call__(self, x):
        k = self.attack if x > self.value else self.release
        self.value += k * (x - self.value)
        return self.value


def strength_gain(strength):
    """UI strength 0-100 -> linear gain (perceptually spread)."""
    s = max(0, min(100, strength)) / 100
    return 0.0 if s == 0 else 2.0 * (12 ** s)


class AudioHaptics:
    def __init__(self):
        self.mode = None                 # "haptic" | "rumble" while running
        self.focus = "bass"
        self.strength = 60
        self.input_level = 0.0           # 0..1 for the UI meter
        self.output_level = 0.0
        self.rumble = (0, 0)             # 0..255 low, high
        self.source_name = ""
        self.error = None
        self._pa = None
        self._in = None
        self._out = None
        self._buf = collections.deque()
        self._lock = threading.Lock()
        self._env_low = Envelope()
        self._env_mid = Envelope()
        self._src_rate = RATE
        self._channels = 2
        self._phase = 0
        self.game_rumble = (0, 0)        # 0..255 heavy, light: mixed into the haptic output
        self._set_filters()

    def _set_filters(self):
        fs = self._src_rate
        if self.focus == "bass":
            self._f_main = _Filter(_sos("lowpass", 180, fs))
        else:
            self._f_main = _Filter(_sos("bandpass", (30, 600), fs))
        self._f_low = _Filter(_sos("lowpass", 150, fs))
        self._f_mid = _Filter(_sos("bandpass", (300, 2500), fs))

    @property
    def running(self):
        return self._in is not None

    # ------------------------------------------------------------------ devices
    @staticmethod
    def find_dualsense_output(pa):
        import pyaudiowpatch as pyaudio
        try:
            wasapi = pa.get_host_api_info_by_type(pyaudio.paWASAPI)
        except OSError:
            return None
        for i in range(pa.get_device_count()):
            d = pa.get_device_info_by_index(i)
            if (d["hostApi"] == wasapi["index"] and d["maxOutputChannels"] >= 4
                    and "dualsense" in d["name"].lower() and not d.get("isLoopbackDevice")):
                return d
        return None

    @staticmethod
    def _loopback_for_default(pa):
        import pyaudiowpatch as pyaudio
        wasapi = pa.get_host_api_info_by_type(pyaudio.paWASAPI)
        out = pa.get_device_info_by_index(wasapi["defaultOutputDevice"])
        if "dualsense" in out["name"].lower():
            raise RuntimeError(t("De controller is je standaard-geluidsapparaat. Kies in Windows je "
                               "speakers of koptelefoon als standaard, anders is er niets om op te vangen."))
        for d in pa.get_loopback_device_info_generator():
            if out["name"] in d["name"]:
                return d
        raise RuntimeError(t("Geen loopback-apparaat gevonden voor {device}", device=out["name"]))

    # ------------------------------------------------------------------ control
    def start(self, mode, focus, strength):
        """mode: 'haptic' or 'rumble'. Returns the mode actually used."""
        self.stop()
        import pyaudiowpatch as pyaudio
        self.focus, self.strength = focus, strength
        self.error = None
        self._pa = pyaudio.PyAudio()
        try:
            src = self._loopback_for_default(self._pa)
            self._src_rate = int(src["defaultSampleRate"])
            self._channels = src["maxInputChannels"]
            self._set_filters()
            self.source_name = src["name"].replace(" [Loopback]", "")
            if mode == "haptic":
                dev = self.find_dualsense_output(self._pa)
                if dev is None:
                    log.info("no DualSense audio device; falling back to rumble")
                    mode = "rumble"
                else:
                    self._out = self._pa.open(
                        format=pyaudio.paFloat32, channels=4, rate=RATE, output=True,
                        output_device_index=dev["index"], frames_per_buffer=BLOCK,
                        stream_callback=self._out_cb)
            self._in = self._pa.open(
                format=pyaudio.paFloat32, channels=src["maxInputChannels"],
                rate=int(src["defaultSampleRate"]), input=True, input_device_index=src["index"],
                frames_per_buffer=BLOCK, stream_callback=self._in_cb)
            self._in.start_stream()
            if self._out:
                self._out.start_stream()
            self.mode = mode
            return mode
        except Exception as e:
            self.error = str(e)
            log.warning("audio haptics failed: %s", e)
            self.stop()
            return None

    def configure(self, focus, strength):
        if focus != self.focus:
            self.focus = focus
            self._set_filters()
        self.strength = strength

    def stop(self):
        for s in (self._in, self._out):
            if s is not None:
                try:
                    s.stop_stream()
                    s.close()
                except Exception:
                    pass
        self._in = self._out = None
        if self._pa is not None:
            try:
                self._pa.terminate()
            except Exception:
                pass
        self._pa = None
        self.mode = None
        self.rumble = (0, 0)
        self.input_level = self.output_level = 0.0
        with self._lock:
            self._buf.clear()

    # ------------------------------------------------------------------ audio callbacks
    def _in_cb(self, in_data, frame_count, time_info, status):
        import pyaudiowpatch as pyaudio
        try:
            x = np.frombuffer(in_data, dtype=np.float32)
            if self._channels > 1:
                x = x.reshape(-1, self._channels).mean(axis=1)
            self.input_level = 0.8 * self.input_level + 0.2 * min(1.0, float(np.sqrt(np.mean(x * x))) * 4)
            gain = strength_gain(self.strength)
            if self.mode == "haptic" or self._out is not None:
                y = np.tanh(self._f_main(x) * gain).astype(np.float32)
                if self._src_rate != RATE and len(y):
                    n = int(round(len(y) * RATE / self._src_rate))
                    y = np.interp(np.linspace(0, len(y) - 1, n), np.arange(len(y)), y).astype(np.float32)
                with self._lock:
                    self._buf.append(y)
                    while len(self._buf) > 4:          # keep latency low
                        self._buf.popleft()
                self.output_level = 0.8 * self.output_level + 0.2 * min(1.0, float(np.abs(y).max()))
            else:
                low = float(np.sqrt(np.mean(self._f_low(x) ** 2)))
                mid = float(np.sqrt(np.mean(self._f_mid(x) ** 2)))
                gate = 0.002
                lv = self._env_low(max(0.0, low - gate) * gain * 1.5)
                mv = self._env_mid(max(0.0, mid - gate) * gain * 0.8)
                self.rumble = (int(min(1.0, lv) * 255), int(min(1.0, mv) * 255))
                self.output_level = max(self.rumble) / 255
        except Exception:
            log.exception("audio input callback")
        return (None, pyaudio.paContinue)

    def _out_cb(self, in_data, frame_count, time_info, status):
        import pyaudiowpatch as pyaudio
        need = frame_count
        parts = []
        with self._lock:
            while need > 0 and self._buf:
                b = self._buf[0]
                if len(b) <= need:
                    parts.append(self._buf.popleft())
                    need -= len(b)
                else:
                    parts.append(b[:need])
                    self._buf[0] = b[need:]
                    need = 0
        mono = np.concatenate(parts) if parts else np.zeros(0, np.float32)
        if len(mono) < frame_count:
            mono = np.concatenate([mono, np.zeros(frame_count - len(mono), np.float32)])
        # With audio haptics on, the controller ignores classic rumble. Synthesise game rumble as
        # low tones instead: heavy motor -> 55 Hz in the left grip, light motor -> 160 Hz in the right.
        ts = (self._phase + np.arange(frame_count)) / RATE
        self._phase = (self._phase + frame_count) % (RATE * 100)
        heavy, light = self.game_rumble
        left = mono + (heavy / 255) * 0.85 * np.sin(2 * np.pi * 55 * ts)
        right = mono + (light / 255) * 0.6 * np.sin(2 * np.pi * 160 * ts)
        out = np.zeros((frame_count, 4), np.float32)
        out[:, 2] = np.clip(left, -1, 1)      # channels 3 and 4 = left and right actuator
        out[:, 3] = np.clip(right, -1, 1)
        return (out.tobytes(), pyaudio.paContinue)

    def test_pulse(self, seconds=0.6):
        """Short haptic test on the actuators (needs USB + DualSense sound device)."""
        import pyaudiowpatch as pyaudio
        pa = pyaudio.PyAudio()
        try:
            dev = self.find_dualsense_output(pa)
            if dev is None:
                raise RuntimeError(t("Geen DualSense-geluidsapparaat gevonden (alleen via USB)."))
            ts = np.arange(int(RATE * seconds)) / RATE
            env = np.minimum(1, ts * 20) * np.minimum(1, (seconds - ts) * 20)
            sig = (np.sin(2 * np.pi * 80 * ts) * 0.8 * env).astype(np.float32)
            out = np.zeros((len(sig), 4), np.float32)
            out[:, 2] = sig
            out[:, 3] = sig
            s = pa.open(format=pyaudio.paFloat32, channels=4, rate=RATE, output=True,
                        output_device_index=dev["index"])
            s.write(out.tobytes())
            s.stop_stream()
            s.close()
        finally:
            pa.terminate()
