"""Obecný detektor YOLOX-m (COCO, Apache-2.0) na dvou čtvercových výřezech (viz zaber.py, v jednotkách 1280x720) převedených na 640.
Ukládá osoby a 'sports ball' v souřadnicích snímku."""
import os, sys; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')); from zaber import V, nacti
import cv2, numpy as np, onnxruntime as ort, pickle
A, B, OUT = (int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]) if len(sys.argv) > 3 else (240, 689, 'out/yolox.pkl')
TILES = V['vyrezy']
g, s = [], []
for st in (8, 16, 32):
    n = 640 // st; yy, xx = np.mgrid[:n, :n]
    g.append(np.stack([xx, yy], -1).reshape(-1, 2)); s.append(np.full((n * n, 1), st))
G, ST = np.concatenate(g), np.concatenate(s)

def session(path='weights/yolox_m.onnx'):
    """GPU, pokud je k dispozici (CUDA, na Windows DirectML), jinak CPU."""
    if hasattr(ort, 'preload_dlls') and 'CUDAExecutionProvider' in ort.get_available_providers(): ort.preload_dlls()
    want = [p for p in ('CUDAExecutionProvider', 'DmlExecutionProvider', 'CPUExecutionProvider') if p in ort.get_available_providers()]
    o = ort.SessionOptions()
    if 'DmlExecutionProvider' in want: o.enable_mem_pattern = False; o.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    ses = ort.InferenceSession(path, o, providers=want)
    print('výpočet běží na:', ses.get_providers()[0], flush=True)
    return ses

def detect(ses, im, tiles=TILES):
    out = []; s = im.shape[0] / 720; n = round(V['strana'] * s); q = n / 640
    for x0, y0 in tiles:
        x0, y0 = round(x0 * s), round(y0 * s)
        t = cv2.resize(im[y0:y0+n, x0:x0+n], (640, 640), interpolation=cv2.INTER_CUBIC if n < 640 else cv2.INTER_AREA)
        o = ses.run(None, {ses.get_inputs()[0].name: t.transpose(2, 0, 1)[None].astype(np.float32)})[0][0]
        c = (o[:, :2] + G) * ST * q + (x0, y0); wh = np.exp(o[:, 2:4]) * ST * q
        for cls, th in ((0, .15), (32, .05)):
            if cls == 0 and y0 == 0: continue        # horní výřez uřezává nohy bližším hráčům
            sc = o[:, 4] * o[:, 5 + cls]; k = sc > th
            out += [(cls, *b) for b in np.hstack([c[k] - wh[k] / 2, wh[k], sc[k, None]])]
    res = []
    for cls in (0, 32):
        d = np.array([r[1:] for r in out if r[0] == cls])
        if len(d):
            for i in np.array(cv2.dnn.NMSBoxes(d[:, :4].tolist(), d[:, 4].tolist(), .01, .5)).ravel(): res.append((cls, *d[i]))
    return res

if __name__ == '__main__':
    ses = session()
    R = {}
    for f in range(A, B + 1):
        R[f] = detect(ses, nacti(f'data/frames/{f:05d}.jpg'))
        if f % 50 == 0: print(f, flush=True)
    pickle.dump(R, open(OUT, 'wb'))
