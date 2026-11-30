"""Find and remove the "sky dome" from studio pictures.

When the studio camera looks down steeply at a flat object (roads, rails, rubble, decals,
wires), it sees the bottom of the game's sky: a dark arc rising from the bottom edge of the
picture, with the sky colour painted in underneath it. It isn't part of the object, and
because it counted as "something in the picture" it also pushed objects off-centre.

Used by capture.py (new pictures come out clean), cutout.py (cut-outs ignore it) and
fix_sky_dome.py (cleans the pictures taken before this existed).
Needs numpy and scipy.
"""
import numpy as np
from PIL import Image
from scipy import ndimage


def bg_colour(a):
    """The studio background colour, from the two top corners (the dome never reaches them)."""
    h, w, _ = a.shape
    k = max(4, min(h, w) // 25)
    c = np.concatenate([a[:k, :k], a[:k, -k:]]).reshape(-1, 3)
    return np.median(c, axis=0)


def find_dome(a, bg=None):
    """Mask of the dome (the dark arc, its pale rim and the fill below it), or None if the
    picture has no dome. a is an RGB array (h, w, 3)."""
    a = np.asarray(a, dtype=np.float32)
    if bg is None:
        bg = bg_colour(a)
    h, w, _ = a.shape
    dark = a.max(axis=2) < min(110, bg.max() * 0.5)
    lab, n = ndimage.label(dark)
    if not n:
        return None
    best = None
    for i, sl in enumerate(ndimage.find_objects(lab), 1):
        ys, xs = sl
        if ys.stop < h * 0.4:              # the dome is never in the top part of the picture
            continue
        if xs.stop - xs.start < w * 0.25:  # a long arc, not a dark detail
            continue
        c = lab[sl] == i
        # it runs off a side edge, or (just the top of the dome peeking up) it touches the
        # bottom edge at both of its ends
        off_side = xs.start <= w * 0.03 or xs.stop >= w * 0.97
        bottom = np.nonzero(c[-1])[0] if ys.stop >= h - 1 else np.array([], int)
        peeks = len(bottom) > 0 and bottom.min() < c.shape[1] * 0.15 and bottom.max() > c.shape[1] * 0.85
        if not (off_side or peeks):
            continue
        size = c.sum()
        if best is None or size > best[1]:
            best = (i, size)
    if best is None:
        return None
    comp = lab == best[0]
    # Fit a smooth curve to the top edge of the arc, ignoring columns where something dark
    # standing in front of it pulled the edge up.
    cols = np.nonzero(comp.any(axis=0))[0]
    tops = np.argmax(comp[:, cols], axis=0)
    for _ in range(3):
        p = np.polyfit(cols, tops, 2)
        keep = np.abs(tops - np.polyval(p, cols)) < max(6, h * 0.02)
        if keep.sum() < len(cols) * 0.5:
            break
        cols, tops = cols[keep], tops[keep]
    p = np.polyfit(cols, tops, 2)
    yy = np.polyval(p, np.arange(w))
    # Make sure it really is the dome and not a long dark object: the dome bows upwards
    # (higher in the middle than at its ends), and its lower end comes down into the bottom
    # half of the picture. Usually it's a thin line; sometimes the game draws it as a solid
    # black hump instead, which must then be truly black and stretch across most of the width.
    thick = comp[:, cols].sum() / max(len(cols), 1)
    solid = thick > h * 0.06
    if p[0] <= 0 or max(yy[cols[0]], yy[cols[-1]]) < h * 0.5:
        return None
    if solid and (np.median(a[comp].max(axis=1)) > 30 or cols[-1] - cols[0] < w * 0.5):
        return None
    # The game draws the dome as a polygon, so its top has corners (a peak in the middle) that
    # a smooth curve cuts through. Where the arc's real top edge is close to the curve, follow
    # the real edge instead; where it's far above, something else is in front, so keep the curve.
    top = np.full(w, np.inf)
    has = comp.any(axis=0)
    top[has] = np.argmax(comp[:, has], axis=0)
    near = has & (yy - top < h * 0.06) & (top - yy < h * 0.06)
    edge = yy.copy()
    edge[near] = np.minimum(yy[near], top[near])
    rows = np.arange(h)[:, None]
    below = rows >= (edge[None, :] - max(8, h * 0.012))
    # Inside the dome clear only colourless pixels (the black arc, its pale rim and the sky
    # fill under it), plus a band along the arc itself: an object standing in front of the
    # dome keeps any real colour it has.
    grey = (a.max(axis=2) - a.min(axis=2)) < 34
    band = np.abs(rows - edge[None, :]) < max(16, h * 0.04)
    # Just above the arc the sky fades a few shades darker (a soft shadow): clear that too, but
    # only pixels within a few shades of the background, so nothing real is touched.
    faint = np.abs(a - bg).max(axis=2) < 14
    fade = (rows >= edge[None, :] - h * 0.09) & faint
    if solid:
        # an object usually stands right on a solid hump, so inside it clear only the black
        # itself, background-coloured pixels and a thin strip along its edge (the soft rim)
        black = a.max(axis=2) < 60
        near_bg = np.abs(a - bg).max(axis=2) < 30
        rim = np.abs(rows - edge[None, :]) < max(6, h * 0.01)
        # dark gaps and shadows between the object's own parts (between planks, say) are as
        # black as the hump: keep any dark pixel enclosed by the object's outline
        # (the hump's own soft outline is only a pixel or two wide: opening drops it)
        # (nor is the hump's darker grey edge: the object is lighter or has some colour)
        dark_grey = grey & (a.max(axis=2) < 110)
        obj = ndimage.binary_opening(~black & ~near_bg & ~dark_grey, iterations=max(2, int(h * 0.003)))
        k = max(3, int(h * 0.015))
        inside = ndimage.binary_fill_holes(ndimage.binary_closing(obj, iterations=k))
        # the hump is the black shape itself, grown a little to take in its soft outline
        hump = ndimage.binary_dilation(ndimage.binary_fill_holes(comp), iterations=max(3, int(h * 0.008)))
        return ((hump | (below & rim)) & (black | near_bg | grey) & ~inside) | (fade & grey)
    return (below & (grey | band)) | (fade & grey)


def object_box(a, bg, tol=18):
    """Bounding box (top, bottom, left, right) of everything that isn't background, or None."""
    m = np.sqrt(((a - bg) ** 2).sum(axis=2)) > tol
    m = ndimage.binary_opening(m, iterations=1)
    ys, xs = np.nonzero(m)
    if len(ys) < 30:
        return None
    return ys.min(), ys.max(), xs.min(), xs.max()


def clean(img, pad=1.15, size=None):
    """Paint the dome out of a studio picture and re-centre the object in a square.

    Returns (picture, status): status is "clean" (no dome, picture unchanged), "fixed" (dome
    removed and the object re-centred) or "empty" (nothing left once the dome is gone - the
    object didn't show up at all, e.g. a thin wire). The picture keeps its size unless size
    is given.
    """
    img = img.convert("RGB")
    a = np.asarray(img).astype(np.float32)
    h, w, _ = a.shape
    bg = bg_colour(a)
    dome = find_dome(a, bg)
    if dome is None:
        return img, "clean"
    a[dome] = bg
    box = object_box(a, bg)
    if box is None:
        return Image.fromarray(a.astype(np.uint8)), "empty"
    t, b, l, r = box
    side = int(max(b - t, r - l) * pad) + 2
    side = max(side, min(h, w) // 4)       # don't blow tiny objects up into a blur
    cy, cx = (t + b) // 2, (l + r) // 2
    out = Image.new("RGB", (side, side), tuple(int(v) for v in bg))
    x0, y0 = cx - side // 2, cy - side // 2
    src = Image.fromarray(a.astype(np.uint8)).crop((max(x0, 0), max(y0, 0), min(x0 + side, w), min(y0 + side, h)))
    out.paste(src, (max(-x0, 0), max(-y0, 0)))
    return out.resize((size or w, size or w), Image.LANCZOS), "fixed"
