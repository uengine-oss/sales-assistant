"""답 음성 만들기 — 이 맥에서 Qwen3-TTS(Alibaba, Apache 2.0 · mlx-audio)로. 글이 밖으로 나가지 않는다.

    .venv/bin/python tools/speak.py "읽을 글" out.m4a     # 한 번
    .venv/bin/python tools/speak.py --serve               # 폴링 에이전트가 띄워 두고 한 줄씩 맡김(모델을 한 번만 올림)
        입력 한 줄: {"text": "…", "out": "…/x.m4a"}   출력 한 줄: {"ok": true, "sec": 6.2, "gen": 2.4} | {"ok": false, "error": "…"}

목소리(sales-agent.json 의 "voice"):
  {"ref_audio": "<기준 녹음 wav>", "ref_text_file": "<그 대본 txt>"}  → Base 모델로 그 목소리를 복제
  없으면 → CustomVoice 모델의 한국어 목소리 sohee
"""
import json, os, subprocess, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = 'mlx-community/Qwen3-TTS-12Hz-1.7B-Base-bf16'
CUSTOM = 'mlx-community/Qwen3-TTS-12Hz-1.7B-CustomVoice-bf16'


def voice():
    v = {}
    for name in ('sales-agent.json', 'config.json'):
        if os.path.exists(os.path.join(ROOT, name)):
            v = json.load(open(os.path.join(ROOT, name), encoding='utf-8')).get('voice') or {}
            break
    ra, rt = os.path.expanduser(v.get('ref_audio', '')), os.path.expanduser(v.get('ref_text_file', ''))
    if ra and rt and os.path.exists(ra) and os.path.exists(rt):
        return {'model': BASE, 'ref_audio': ra, 'ref_text': open(rt, encoding='utf-8').read().strip()}
    return {'model': CUSTOM, 'speaker': v.get('speaker', 'sohee')}


class Speaker:
    def __init__(self):
        import numpy as np, soundfile as sf
        from mlx_audio.tts.utils import load_model
        self.np, self.sf = np, sf
        self.v = voice()
        self.m = load_model(self.v['model'])

    def say(self, text, out):
        t0 = time.time()
        if 'ref_audio' in self.v:
            r = self.m.generate(text=text, ref_audio=self.v['ref_audio'], ref_text=self.v['ref_text'], lang_code='korean')
        else:
            r = self.m.generate_custom_voice(text=text, speaker=self.v['speaker'], language='Korean', instruct='또렷하고 친절한 비서 말투. 너무 빠르지 않게.')
        a = self.np.concatenate([self.np.array(x.audio) for x in r])
        raw = out + '.wav'
        self.sf.write(raw, a, self.m.sample_rate)
        gen = time.time() - t0
        subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', raw, '-ac', '1', '-c:a', 'aac', '-b:a', '48k', out], check=True)
        os.remove(raw)
        return {'ok': True, 'sec': round(len(a) / self.m.sample_rate, 1), 'gen': round(gen, 1)}


def serve():
    out = sys.stdout
    sys.stdout = sys.stderr  # (모델이 찍는 글은 stderr 로 — stdout 은 주고받는 JSON 한 줄씩만)
    sp = Speaker()
    out.write(json.dumps({'ok': True, 'ready': sp.v['model'].split('/')[-1]}) + '\n'); out.flush()
    for line in sys.stdin:
        try:
            job = json.loads(line)
            res = sp.say(job['text'], job['out'])
        except Exception as e:  # 한 건이 실패해도 서버는 계속
            res = {'ok': False, 'error': repr(e)[:300]}
        out.write(json.dumps(res, ensure_ascii=False) + '\n'); out.flush()


if __name__ == '__main__':
    if sys.argv[1:2] == ['--serve']:
        serve()
    else:
        print(Speaker().say(sys.argv[1], sys.argv[2]))
