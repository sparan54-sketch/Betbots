"""Build docs/img/chode-city-calm.jpg from Joe's docs/img/chode-city.jpg (Dec 29, 2026).

Joe asked for a calmer Chode City with everyone relaxed and Ryemoto Tagamelder standing where Chode stood. This keeps
Joe's picture and edits it in place: Chode is painted out (wall, couch and carpet rebuilt), the hammer, knives, sweat
and alarm marks are removed, the wife and kids get calm faces, she raises a cup and he holds two hot dogs, and the
speech bubbles say calm things. Ryemoto himself is drawn on top by the page (docs/index.html, chodeScene) so he can bow.
Run from the repo root: python3 tools/calm_chode_city.py  (needs numpy, pillow, opencv-python-headless)
"""
import numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont

SRC, OUT = "docs/img/chode-city.jpg", "docs/img/chode-city-calm.jpg"
FONT = "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"
a = np.array(Image.open(SRC).convert("RGB"))
o = a.copy()

# 1. Chode out: wall planks repeat every 70px, the couch is the same across each row, the carpet comes from a clean patch
for y in range(470, 1052):
    for x in range(598, 930):
        p = a[y, x].astype(int)
        if x >= 808 and y < 578:                       # the speech bubble stays; only his blue sweat drop goes
            if not p[2] > p[0] + 40: continue
        elif x >= 881 and not 850 <= y < 968: continue  # past his edge only the thrown can goes
        if y < 746:
            sx = x
            while sx > 597: sx -= 70
            o[y, x] = a[y, sx]
        elif y < 968: o[y, x] = a[y, 950]
        else: o[y, x] = a[990 + (y - 968), 1464 + (x - 598) % 96]

def skin(px): return px[0] > 150 and px[0] > px[2] + 50 and px[1] > 100 and abs(int(px[0]) - int(px[1])) > 25   # arms and fists stay
def light_skin(px): return px[0] > 200 and px[1] > 150 and px[2] > 105                   # her fist, not the tan hammer handle

def erase(poly_list, keep_skin=True, radius=5, grow=0):
    m = np.zeros(o.shape[:2], np.uint8)
    for poly in poly_list: cv2.fillPoly(m, [np.array(poly, np.int32)], 255)
    if grow: m = cv2.dilate(m, np.ones((2 * grow + 1, 2 * grow + 1), np.uint8))
    if keep_skin:
        ys, xs = np.nonzero(m)
        for y, x in zip(ys, xs):
            if skin(o[y, x].astype(int)): m[y, x] = 0
    o[:] = cv2.cvtColor(cv2.inpaint(cv2.cvtColor(o, cv2.COLOR_RGB2BGR), m, radius, cv2.INPAINT_TELEA), cv2.COLOR_BGR2RGB)

def carpet(x, y): return a[990 + (y - 900) % 88, 1464 + x % 96]   # a clean 96x88 patch of carpet, tiled

def mask_of(polys, grow=0, line=None):
    m = np.zeros(o.shape[:2], np.uint8)
    for poly in polys: cv2.fillPoly(m, [np.array(poly, np.int32)], 255)
    if line: cv2.line(m, *line)
    return cv2.dilate(m, np.ones((2 * grow + 1, 2 * grow + 1), np.uint8)) if grow else m

# 2. The hammer. The TV and its bezel are flat rows; below them the wall planks run straight down, so each wall pixel
#    is copied from the same column higher up (already cleaned), top to bottom. Her fist and arm stay.
hm = mask_of([[(1090, 646), (1099, 627), (1119, 629), (1163, 648), (1166, 698), (1148, 698), (1134, 678), (1118, 678)]], grow=3,
             line=((1128, 666), (1058, 792), 255, 28))
for y, x in zip(*np.nonzero(hm)):                       # np.nonzero walks rows top to bottom
    if light_skin(o[y, x].astype(int)): continue
    o[y, x] = a[y, 1045] if y < 697 else a[y, x - 70] if y < 741 else o[y - 34, x]

# 3. The knives and the "!" marks. Left of the couch is carpet, then the couch's dark arm, then the seat and back
#    (each the same all the way across a row), carpet under the couch, and the couch's black leg is put back.
km = mask_of([[(420, 886), (437, 882), (467, 985), (475, 1021), (451, 1025), (443, 990)],
              [(568, 884), (588, 889), (561, 990), (558, 1023), (530, 1021), (541, 988)],
              [(504, 930), (544, 930), (544, 973), (504, 973)]], grow=3)
for y, x in zip(*np.nonzero(km)):
    if skin(o[y, x].astype(int)): continue
    if y < 966: o[y, x] = carpet(x, y) if x < 427 else a[y, 480] if x < 493 else o[y, 610]
    else: o[y, x] = carpet(x, y)
    if 459 <= x <= 472 and 966 <= y <= 998: o[y, x] = (38, 29, 21)
for y, x in zip(*np.nonzero(mask_of([[(294, 914), (313, 914), (313, 948), (294, 948)]]))): o[y, x] = carpet(x, y)

# every sweat drop and sweat line: light blue pixels near the wife's head and the chef's head
sweat = np.zeros(o.shape[:2], np.uint8)
for (x0, y0, x1, y1) in ((1150, 600, 1380, 760), (360, 900, 410, 950)):
    blk = o[y0:y1, x0:x1].astype(int)
    hit = (blk[:, :, 2] > blk[:, :, 0] + 35) & (blk[:, :, 2] > 120)
    sweat[y0:y1, x0:x1][hit] = 255
sweat = cv2.dilate(sweat, np.ones((11, 11), np.uint8))   # takes the white shine on each drop too
o[:] = cv2.cvtColor(cv2.inpaint(cv2.cvtColor(o, cv2.COLOR_RGB2BGR), sweat, 4, cv2.INPAINT_TELEA), cv2.COLOR_BGR2RGB)

# 4. Calm faces, drawn 4x and scaled down so the lines are smooth like the rest of the art
K = 4
def face(cx, cy, rx, ry, skin_rgb, eyes, mouth, brows=None, blush=None, lw=2.5):
    box = (int(cx - rx - 12), int(cy - ry - 16), int(cx + rx + 12), int(cy + ry + 12))
    w, h = box[2] - box[0], box[3] - box[1]
    layer = Image.new("RGBA", (w * K, h * K), (0, 0, 0, 0)); d = ImageDraw.Draw(layer)
    P = lambda x, y: ((x - box[0]) * K, (y - box[1]) * K)
    # erase the old eyes, brows and mouth only (anything inside the face that is far from the skin tone), so the
    # face keeps its own shading and no outline of a pasted circle shows
    m = np.zeros(o.shape[:2], np.uint8); cv2.ellipse(m, (int(cx), int(cy)), (int(rx), int(ry)), 0, 0, 360, 255, -1)
    dist = np.abs(o.astype(int) - np.array(skin_rgb)).sum(2)
    feat = cv2.dilate(((m > 0) & (dist > 50)).astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool) & (m > 0)
    good = ((dist <= 50) & ~feat).astype(np.float32)
    img = o.astype(np.float32)
    for k in (9, 17, 33, 65):                            # fill from skin pixels only, widening until every hole is filled
        S = cv2.blur(img * good[..., None], (k, k)); C = cv2.blur(good, (k, k))
        put = feat & (C > 0.02)
        o[put] = (S[put] / C[put][:, None]).astype(np.uint8); feat &= ~put
    ink = (52, 34, 26, 255)
    if blush:
        for bx, by, br in blush:
            (u0, v0), (u1, v1) = P(bx - br, by - br * .7), P(bx + br, by + br * .7)
            d.ellipse([u0, v0, u1, v1], fill=(236, 140, 130, 110))
    for ex, ey, ew in eyes:                              # closed, peaceful eyes: a soft downward curve
        (u0, v0), (u1, v1) = P(ex - ew, ey - ew * .6), P(ex + ew, ey + ew * .6)
        d.arc([u0, v0, u1, v1], 15, 165, fill=ink, width=int(lw * K))
    if brows:
        for bx0, by0, bx1, by1 in brows:
            (u0, v0), (u1, v1) = P(bx0, by0 - 4), P(bx1, by1 + 6)
            d.arc([u0, v0, u1, v1], 200, 340, fill=(105, 66, 38, 255), width=int(lw * K))
    mx, my, mw = mouth                                    # a relaxed smile
    (u0, v0), (u1, v1) = P(mx - mw, my - mw * .7), P(mx + mw, my + mw * .7)
    d.arc([u0, v0, u1, v1], 20, 160, fill=ink, width=int(lw * 1.1 * K))
    layer = layer.resize((w, h), Image.LANCZOS)
    base = Image.fromarray(o).convert("RGBA"); base.alpha_composite(layer, box[:2]); o[:] = np.array(base.convert("RGB"))

def sample(x, y): return tuple(int(v) for v in a[y, x])
def face_tone(x0, y0, x1, y1):
    blk = a[y0:y1, x0:x1].reshape(-1, 3) // 4 * 4
    vals, n = np.unique(blk, axis=0, return_counts=True); return tuple(int(v) + 2 for v in vals[np.argmax(n)])
face(1219, 739, 41, 37, (239, 191, 139), eyes=[(1198, 721, 9), (1235, 721, 9)], mouth=(1219, 752, 12),
     brows=[(1188, 706, 1207, 706), (1226, 706, 1245, 706)], blush=[(1194, 742, 7), (1245, 742, 7)], lw=2.6)
face(349, 963, 16, 15, face_tone(328, 945, 370, 985), eyes=[(343, 954, 5), (358, 954, 5)], mouth=(351, 966, 7), blush=[(337, 963, 4), (364, 963, 4)], lw=1.8)
face(509, 1008, 19, 17, (188, 133, 76), eyes=[(500, 999, 5), (517, 999, 5)], mouth=(509, 1011, 7), blush=[(495, 1008, 4), (523, 1008, 4)], lw=1.8)

# 5. Things in hand: her cup (a toast) and his two hot dogs, each in front of the background but behind the fingers
def held(draw_fn, box, keep):
    base = Image.fromarray(o).convert("RGBA")
    w, h = box[2] - box[0], box[3] - box[1]
    layer = Image.new("RGBA", (w * K, h * K), (0, 0, 0, 0)); draw_fn(ImageDraw.Draw(layer), lambda x, y: ((x - box[0]) * K, (y - box[1]) * K))
    layer = layer.resize((w, h), Image.LANCZOS)
    fingers = base.crop(box); fa = np.array(fingers)
    base.alpha_composite(layer, box[:2])
    if keep:
        mask = np.array([[255 if keep(fa[j, i]) else 0 for i in range(w)] for j in range(h)], np.uint8)
        base.paste(fingers, box[:2], Image.fromarray(mask))
    o[:] = np.array(base.convert("RGB"))

def cup(d, P):
    d.polygon([P(1078, 688), P(1110, 688), P(1106, 728), P(1082, 728)], fill=(208, 42, 46, 255))
    d.rectangle([P(1077, 686), P(1111, 692)], fill=(250, 246, 240, 255))
    d.line([P(1083, 700), P(1105, 700)], fill=(170, 30, 34, 255), width=2 * K)
# her fingers close into one fist where the handle used to pass between them
cv2.ellipse(o, (1088, 741), (12, 13), 0, 0, 360, (238, 188, 139), -1)
held(cup, (1070, 680, 1120, 735), light_skin)

def hotdog(d, P, x, y):                                    # upright in the hand, bun around a sausage, mustard zigzag
    d.rounded_rectangle([P(x - 7, y - 34), P(x + 7, y)], radius=7 * K, fill=(222, 168, 96, 255))
    d.rounded_rectangle([P(x - 4, y - 39), P(x + 4, y + 3)], radius=4 * K, fill=(178, 70, 52, 255))
    pts = [P(x - 3 + (6 if i % 2 else 0), y - 33 + i * 5) for i in range(7)]
    d.line(pts, fill=(246, 206, 40, 255), width=int(1.6 * K))
def hand(d, P, x, y): d.ellipse([P(x - 6, y - 6), P(x + 6, y + 6)], fill=sample(470, 1030) + (255,))
def kid_hands(d, P):
    for x, y in ((462, 1012), (543, 1012)): hotdog(d, P, x, y)
    for x, y in ((462, 1012), (543, 1012)): hand(d, P, x, y)
held(kid_hands, (440, 960, 570, 1030), None)

# leftovers of the hammer: a faint line of its edge right of the cup and a sliver below her fist
for y in range(675, 712):
    for x in range(1112, 1136):
        if o[y, x].astype(int).sum() > 300: o[y, x] = a[y, 1045] if y < 697 else a[y, x - 70]
for y in range(774, 808):
    for x in range(1056, 1086):
        if np.abs(o[y, x].astype(int) - (60, 43, 33)).sum() > 45: o[y, x] = (60, 43, 33)

# 6. Calm words in the speech bubbles
def bubble(box, lines, size):
    img = Image.fromarray(o); d = ImageDraw.Draw(img); d.rectangle(box, fill=(255, 255, 255))
    f = ImageFont.truetype(FONT, size); lh = size * 1.15; top = (box[1] + box[3]) / 2 - lh * len(lines) / 2
    for i, t in enumerate(lines):
        tw = d.textlength(t, font=f); d.text(((box[0] + box[2]) / 2 - tw / 2, top + i * lh), t, font=f, fill=(20, 20, 20))
    o[:] = np.array(img)
bubble((826, 441, 1008, 543), ["BREATHE.", "WE BOW, THEN", "WE BET."], 25)
bubble((1343, 598, 1562, 668), ["WHO WANTS", "BURGERS?"], 25)

Image.fromarray(o).save(OUT, quality=88, optimize=True)
print("wrote", OUT)
