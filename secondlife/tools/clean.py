import sys, cv2, numpy as np
src, out = sys.argv[1], sys.argv[2]
im = cv2.imread(src)
h, w = im.shape[:2]
hsv = cv2.cvtColor(im, cv2.COLOR_BGR2HSV)
b, g, r = [im[..., i].astype(int) for i in range(3)]
roi = np.zeros((h, w), bool); roi[100:490, 480:1440] = True
yellow = (r > 190) & (g > 140) & (b < 130) & (r - b > 90)
dark = hsv[..., 2] < 75
m = ((yellow | dark) & roi).astype(np.uint8) * 255
m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
m = cv2.dilate(m, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (19, 19)))
m = (m & (roi.astype(np.uint8) * 255))
cv2.imwrite('mask.png', m)
res = cv2.inpaint(im, m, 7, cv2.INPAINT_TELEA)
# soften inpainted area a bit & add grain so it does not look smeared
blur = cv2.GaussianBlur(res, (0, 0), 6)
mf = cv2.GaussianBlur(m, (0, 0), 5).astype(np.float32)[..., None] / 255
res = (res * (1 - mf) + blur * mf).astype(np.uint8)
noise = np.random.default_rng(1).normal(0, 2.2, res.shape).astype(np.float32)
res = np.clip(res + noise * mf, 0, 255).astype(np.uint8)
cv2.imwrite(out, res)
print('masked px', int((m > 0).sum()))
