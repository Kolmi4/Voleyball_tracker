"""Detail 44x44 px (v 1280x720) kolem ručního označení (4x), pro kontrolu a opravu."""
from zaber import nacti
import cv2, numpy as np, re, sys
L = [tuple(map(int, s.split())) for s in re.split('[;\n]', open(sys.argv[1]).read()) if s.strip()]
T = []
for f, x, y in L:
    a = nacti(f'data/frames/{f:05d}.jpg'); c = a.shape[0] / 720
    a = cv2.getRectSubPix(a, (round(44 * c),) * 2, (x * c, y * c))
    a = cv2.resize(a, (176, 176), interpolation=cv2.INTER_CUBIC)
    for a0, b0, a1, b1 in ((88,0,88,12),(88,164,88,176),(0,88,12,88),(164,88,176,88)): cv2.line(a, (a0,b0), (a1,b1), (0,255,0), 1)
    cv2.putText(a, str(f), (3, 14), 0, .45, (0, 0, 255), 1); cv2.rectangle(a, (0,0), (175,175), (0,0,0), 1); T.append(a)
while len(T) % 11: T.append(T[0] * 0)
R = [np.hstack(T[i:i+11]) for i in range(0, len(T), 11)]
for n in range(0, len(R), 7): cv2.imwrite(f'out/lab/c{n//7}.png', np.vstack(R[n:n+7]))
