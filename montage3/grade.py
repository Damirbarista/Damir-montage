"""Цветокор: 3D LUT в OKLab, одинаковый на весь дубль (без мерцания) + мягкий финиш."""
import numpy as np, cv2
EV, WB = .04, (.985, 1.0, 1.075)
M1 = np.array([[.4122214708, .5363325363, .0514459929], [.2119034982, .6806995451, .1073969566], [.0883024619, .2817188376, .6299787005]])
M2 = np.array([[.2104542553, .7936177850, -.0040720468], [1.9779984951, -2.4285922050, .4505937099], [.0259040371, .7827717662, -.8086757660]])
I1, I2 = np.linalg.inv(M1), np.linalg.inv(M2)
bump = lambda h, c, w: np.exp(-.5 * (((h - c + 180) % 360 - 180) / w) ** 2)


def ss(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def look(rgb):
    lab = np.cbrt((np.power(rgb, 2.3) * np.array(WB) * 2 ** EV) @ M1.T) @ M2.T
    L, a, b = np.moveaxis(lab, -1, 0)
    # мягкая S-кривая: плотнее тени, плечо в светах без обрезки
    p = .62
    L = np.clip(L, 0, 1.15)
    c = np.where(L < p, p * (L / p) ** 1.22, p + (1 - p) * (1 - np.exp(-1.0 * (L - p) / (1 - p))) / (1 - np.exp(-1.0)) * .97)
    L2 = .022 + c * .965
    C, H = np.hypot(a, b), np.degrees(np.arctan2(b, a)) % 360
    dh = (8 * bump(H, 22, 16) * ss(.17 - C, 0, .05) - 3 * bump(H, 100, 14)) * ss(C, .01, .05)   # розовая кожа -> тёплая
    sat = (1.07 + .07 * bump(H, 48, 16) - .24 * bump(H, 92, 15) * ss(L, .62, .85)               # стена спокойнее
           - .28 * bump(H, 235, 38))                                                            # синий холодильник не отвлекает
    sat *= (1 - .3 * ss(L, .88, 1)) * (.75 + .25 * ss(L, .12, .36))
    C2, H2 = C * sat, np.radians(H + dh)
    C2 = np.where(C2 > .16, .16 + (C2 - .16) * .65, C2)
    sh, hi = 1 - ss(L2, .12, .5), ss(L2, .5, .88) * (1 - .6 * ss(L2, .9, 1))
    a2 = C2 * np.cos(H2) - .005 * sh + .001 * hi
    b2 = C2 * np.sin(H2) - .006 * sh + .005 * hi
    o = np.stack([L2, a2, b2], -1) @ I2.T
    return np.clip(np.power(np.clip((o ** 3) @ I1.T, 0, 1), 1 / 2.3), 0, 1)


def write_cube(path, n=49):
    g = np.linspace(0, 1, n)
    b, gg, r = np.meshgrid(g, g, g, indexing="ij")
    with open(path, "w") as f:
        f.write(f"LUT_3D_SIZE {n}\n")
        np.savetxt(f, look(np.stack([r, gg, b], -1)).reshape(-1, 3), fmt="%.6f")


_w = {}
def finish(x, rng):
    """x: float32 RGB 0..1 -> uint8 с дизерингом (стены без полос)"""
    h, w = x.shape[:2]
    if not _w:
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        d = np.sqrt(((xx / w - .5) / .72) ** 2 + ((yy / h - .46) / .66) ** 2)
        _w[0] = (1 - .20 * ss(d, .5, 1.25)) * (1 - .13 * ss(.27 - yy / h, 0, .22))      # лёгкая виньетка, верх чуть темнее под текст
        _w[0] = _w[0][..., None].astype(np.float32)
    lum = x @ np.array([.21, .72, .07], np.float32)
    loc = cv2.resize(cv2.GaussianBlur(cv2.resize(lum, (w // 8, h // 8), interpolation=cv2.INTER_AREA), (0, 0), 9), (w, h))
    x = x + ((lum - loc) * .06 * (1 - np.abs(2 * lum - 1)))[..., None]
    x = x * _w[0]
    n = rng.random((h, w, 1), np.float32) + rng.random((h, w, 1), np.float32) - 1
    return (np.clip(x, 0, 1) * 255 + n * .8 + .5).clip(0, 255).astype(np.uint8)
