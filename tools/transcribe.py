"""회의 녹음 받아쓰기 — 이 맥에서(Whisper large-v3-turbo, MLX). 음성이 밖으로 나가지 않는다.

    .venv/bin/python tools/transcribe.py <녹음 파일> <받아쓰기.txt>

출력: 줄마다 「[분:초] 말」. 화자는 나누지 않는다(회의록 스킬이 내용으로 가늠한다).
"""
import sys, time

import mlx_whisper

MODEL = 'mlx-community/whisper-large-v3-turbo'


def main(src, out):
    t0 = time.time()
    r = mlx_whisper.transcribe(src, path_or_hf_repo=MODEL, language='ko', condition_on_previous_text=False)
    segs = r.get('segments') or []
    lines = []
    for s in segs:
        text = s['text'].strip()
        if not text or (lines and lines[-1].endswith(text)):  # (같은 말이 되풀이되는 Whisper 버릇 하나 걸러냄)
            continue
        m, sec = divmod(int(s['start']), 60)
        lines.append(f'[{m:02d}:{sec:02d}] {text}')
    with open(out, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')
    length = segs[-1]['end'] if segs else 0
    print(f'{len(lines)}줄 · 녹음 {length / 60:.1f}분 · 받아쓰기 {time.time() - t0:.0f}초')


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
