"""Extract Pixel Art Atlas sprites to PNG files.

Filename: "<subject>, <caption>.png". The first occurrence of a name goes to
images/, the k-th duplicate to dup<k-1>/, so every folder holds unique names.
"""

import json
import re
import time
from collections import Counter
from multiprocessing import Pool
from pathlib import Path

import numpy as np
from PIL import Image

DATASET = Path(__file__).resolve().parent.parent / "dataset" / "pixel-art-16x16-1.4m"
WORKERS = 16
CHUNK = 4000
INVALID = re.compile(r'[<>:"/\\|?*\x00-\x1f]')

_tokens = None
_palette = None  # RGBA palette, alpha=0 for index 0


def sanitize(name: str) -> str:
    return INVALID.sub("_", name).rstrip(" .")


def plan_jobs() -> list[tuple[int, str, str]]:
    objs = json.loads((DATASET / "objects.json").read_text(encoding="utf-8"))
    caps = json.loads((DATASET / "captions.json").read_text(encoding="utf-8"))
    seen: Counter[str] = Counter()
    jobs = []
    for i, (obj, cap) in enumerate(zip(objs, caps)):
        name = sanitize(f"{obj}, {cap}") + ".png"
        rank = seen[name.casefold()]  # NTFS is case-insensitive
        seen[name.casefold()] += 1
        jobs.append((i, "images" if rank == 0 else f"dup{rank}", name))
    return jobs


def init_worker() -> None:
    global _tokens, _palette
    _tokens = np.load(DATASET / "tokens.npy", mmap_mode="r", allow_pickle=False)
    rgb = np.load(DATASET / "palette.npy", allow_pickle=False)
    alpha = np.full((len(rgb), 1), 255, np.uint8)
    alpha[0, 0] = 0
    _palette = np.concatenate([rgb, alpha], axis=1)


def run(chunk: list[tuple[int, str, str]]) -> int:
    for i, folder, name in chunk:
        rgba = _palette[np.asarray(_tokens[i]).reshape(16, 16)]
        Image.fromarray(rgba, "RGBA").save(DATASET / folder / name, compress_level=1)
    return len(chunk)


def main() -> None:
    jobs = plan_jobs()
    for folder in {f for _, f, _ in jobs}:
        (DATASET / folder).mkdir(exist_ok=True)
    chunks = [jobs[i : i + CHUNK] for i in range(0, len(jobs), CHUNK)]
    t0 = time.time()
    done = 0
    with Pool(WORKERS, initializer=init_worker) as pool:
        for n in pool.imap_unordered(run, chunks):
            done += n
            rate = done / (time.time() - t0)
            print(f"{done}/{len(jobs)}  {rate:.0f}/s  eta {(len(jobs) - done) / max(rate, 1):.0f}s", flush=True)
    print(f"finished in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
