"""Listy pro ruční označení míče: výřez x 440-860, y 60-480, křížky po 60 px."""
import os; os.makedirs("out/lab", exist_ok=True)
import cv2, numpy as np, sys
F = list(range(int(sys.argv[1]), int(sys.argv[2]) + 1, int(sys.argv[3]))); X, Y = 440, 60
for s in range(0, len(F), 16):
    T = []
    for f in F[s:s+16]:
        a = cv2.imread(f'data/frames/{f:05d}.jpg')[Y:Y+420, X:X+420].copy()
        for x in range(60, 420, 60):
            for y in range(60, 420, 60): cv2.drawMarker(a, (x, y), (255, 255, 0), 0, 5, 1)
            cv2.putText(a, str(X+x), (x-10, 418), 0, .33, (0, 255, 255), 1); cv2.putText(a, str(Y+x), (0, x+4), 0, .33, (0, 0, 255), 1)
        cv2.putText(a, str(f), (2, 16), 0, .55, (0, 0, 255), 2); cv2.rectangle(a, (0, 0), (419, 419), (0, 0, 0), 1); T.append(a)
    while len(T) < 16: T.append(T[0] * 0)
    cv2.imwrite(f'out/lab/{sys.argv[4]}{s//16:02d}.png', np.vstack([np.hstack(T[i:i+4]) for i in range(0, 16, 4)]))
