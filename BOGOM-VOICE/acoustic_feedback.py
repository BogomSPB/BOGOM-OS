"""Learn short addressed utterances from corrections using local acoustic examples."""
import base64
from difflib import SequenceMatcher
import hashlib
import re
import wave

STEPS, BANDS = 24, 24
MAX_RECORDS = 64
SENSITIVE = {"да", "нет", "не", "никогда", "стоп", "выход", "отмени", "отмена",
             "помощь", "перезапусти", "открой", "закрой", "подтверждаю"}


def _words(text):
    if not isinstance(text, str) or not text.isprintable() or not 1 <= len(text) <= 160 or "/" in text:
        return []
    return re.findall(r"[а-яё]+", text.casefold())


def _permitted(text):
    words = _words(text)
    return len(words) >= 2 and not SENSITIVE.intersection(words)


def extract_features(wav_path):
    """Keep only a quantized time/frequency envelope and a duplicate-detection hash."""
    try:
        import numpy as np
        with wave.open(str(wav_path), "rb") as wav:
            rate, count = wav.getframerate(), wav.getnframes()
            if (wav.getnchannels() != 1 or wav.getsampwidth() != 2 or wav.getcomptype() != "NONE"
                    or not 16000 <= rate <= 48000 or not 0.22 * rate <= count <= 15 * rate):
                return None
            data = wav.readframes(count)
            if len(data) != count * 2:
                return None
        pcm = np.frombuffer(data, dtype="<i2").astype(np.float32) / 32768
        # All input rates use the same physical time windows and frequency bands.
        width, hop = int(0.030 * rate), int(0.012 * rate)
        frames = np.lib.stride_tricks.sliding_window_view(pcm, width)[::hop]
        rms = np.sqrt(np.mean(frames ** 2, axis=1))
        active = np.flatnonzero(rms > max(0.002, float(rms.max()) * 0.05))
        if len(active) < 10:
            return None
        frames = frames[active[0]:active[-1] + 1]
        spectrum = np.abs(np.fft.rfft(frames * np.hanning(width))) ** 2
        hz = np.fft.rfftfreq(width, 1 / rate)
        edges = np.geomspace(650 + 100, 650 + 7100, BANDS + 1) - 650
        bands = np.stack([spectrum[:, (hz >= lo) & (hz < hi)].mean(axis=1)
                          for lo, hi in zip(edges, edges[1:])], axis=1)
        level = np.log(np.maximum(bands, 0.00001))
        position = np.linspace(0, len(frames) - 1, STEPS)
        grid = np.stack([np.interp(position, np.arange(len(frames)), col) for col in level.T], axis=1)
        grid -= grid.mean(axis=1, keepdims=True)
        grid /= np.maximum(1, np.linalg.norm(grid, axis=1, keepdims=True))
        packed = np.rint(grid * 120).astype(np.int8).tobytes()
        return {"sha": hashlib.sha256(data).hexdigest(),
                "grid": base64.b64encode(packed).decode("ascii")}
    except (ImportError, OSError, EOFError, ValueError, wave.Error):
        return None


def _valid(feature):
    if not isinstance(feature, dict) or set(feature) != {"sha", "grid"}:
        return False
    sha, grid = feature["sha"], feature["grid"]
    if not isinstance(sha, str) or not re.fullmatch(r"[a-f0-9]{64}", sha):
        return False
    if not isinstance(grid, str) or len(grid) != STEPS * BANDS * 4 // 3:
        return False
    try:
        return len(base64.b64decode(grid, validate=True)) == STEPS * BANDS
    except ValueError:
        return False


def _similarity(left, right):
    """Align the frequency envelopes with a bounded difference in speaking rate."""
    import numpy as np
    def unpack(value):
        return np.frombuffer(base64.b64decode(value), np.int8).reshape(STEPS, BANDS).astype(np.float32)
    cost = 1 - np.clip(unpack(left) @ unpack(right).T / (120 ** 2), -1, 1)
    distance = np.full((STEPS + 1, STEPS + 1), np.inf)
    distance[0, 0] = 0
    for i in range(1, STEPS + 1):
        for j in range(max(1, i - 4), min(STEPS, i + 4) + 1):
            step = cost[i - 1, j - 1]
            distance[i, j] = min(distance[i - 1, j - 1] + 2 * step,
                                 distance[i - 1, j] + step + 0.04,
                                 distance[i, j - 1] + step + 0.04)
    return 1 - distance[-1, -1] / (2 * STEPS)


class AcousticFeedback:
    def __init__(self):
        self.records = []

    def dump(self):
        return [r.copy() for r in self.records]

    @classmethod
    def restore(cls, state):
        result = cls()
        if not isinstance(state, list) or len(state) > MAX_RECORDS:
            raise ValueError("Недопустимый размер акустического словаря.")
        for row in state:
            if not isinstance(row, dict) or set(row) != {"sha", "grid", "heard", "corrected"}:
                raise ValueError("Недопустимый акустический пример.")
            feature = {key: row[key] for key in ("sha", "grid")}
            if not _valid(feature) or not all(_permitted(row[k]) for k in ("heard", "corrected")):
                raise ValueError("Повреждённый акустический пример.")
            result.records.append(row.copy())
        return result

    def note(self, features, corrected, heard=None):
        if not _valid(features) or not _permitted(heard) or not _permitted(corrected):
            return
        # A replay is one example. A new label on a replay replaces its old label.
        self.records = [r for r in self.records if r["sha"] != features["sha"]
                        and r["grid"] != features["grid"]]
        self.records.append({**features, "heard": heard, "corrected": corrected})
        self.records = self.records[-MAX_RECORDS:]

    def suggestion(self, features, heard):
        if not _valid(features) or not _permitted(heard) or len(self.records) < 2:
            return None
        text = " ".join(_words(heard))
        candidates = {}
        for row in self.records:
            related = SequenceMatcher(None, text, " ".join(_words(row["heard"]))).ratio()
            if related < 0.58:
                continue
            if _similarity(features["grid"], row["grid"]) >= 0.84:
                label = " ".join(_words(row["corrected"]))
                candidates.setdefault(label, []).append(row["corrected"])
        if len(candidates) == 1:
            examples = next(iter(candidates.values()))
            if len(examples) >= 2:
                return examples[-1]
        return None
