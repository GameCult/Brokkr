"""The arithmetic of mesh polish: numpy only, no bpy, so every rule here is tested without Blender.

A mesh is three arrays: V (n,3) positions, T (m,3) vertex indices of triangles, UV (m,3,2) per-corner texture
coordinates. Generated meshes (Tripo and its kin) and glTF imports split vertices at every UV seam, so topology
is always judged on welded positions (weld), never on the raw indices.
"""
from __future__ import annotations

import numpy as np


def weld(V: np.ndarray, T: np.ndarray, tolerance: float) -> tuple[np.ndarray, np.ndarray]:
    """(welded vertex id per vertex, T rewritten to welded ids): vertices in the same tolerance cell are one."""
    cells = np.round(np.asarray(V, dtype=np.float64) / max(tolerance, 1e-12)).astype(np.int64)
    _, ids = np.unique(cells, axis=0, return_inverse=True)
    ids = ids.reshape(-1)
    return ids, ids[T]


def components(count: int, pairs: np.ndarray) -> np.ndarray:
    """Connected-component label (the smallest member id) for each of count nodes joined by pairs (k,2)."""
    parent = np.arange(count, dtype=np.int64)
    if len(pairs) == 0:
        return parent
    a, b = pairs[:, 0], pairs[:, 1]
    while True:
        pa, pb = parent[a], parent[b]
        if np.array_equal(pa, pb):
            return parent
        np.minimum.at(parent, np.maximum(pa, pb), np.minimum(pa, pb))
        while True:
            hop = parent[parent]
            if np.array_equal(hop, parent):
                break
            parent = hop


def triangle_areas(V: np.ndarray, T: np.ndarray) -> np.ndarray:
    a, b, c = V[T[:, 0]], V[T[:, 1]], V[T[:, 2]]
    return 0.5 * np.linalg.norm(np.cross(b - a, c - a), axis=1)


def edge_census(TW: np.ndarray) -> dict[str, int]:
    """Edges of the welded triangles by how many triangles use them: 1 is an open boundary, 3 or more is
    non-manifold. Triangles that collapsed in the weld (two corners equal) are left out."""
    live = (TW[:, 0] != TW[:, 1]) & (TW[:, 1] != TW[:, 2]) & (TW[:, 0] != TW[:, 2])
    tw = TW[live]
    edges = np.sort(np.concatenate([tw[:, [0, 1]], tw[:, [1, 2]], tw[:, [2, 0]]]), axis=1)
    _, counts = np.unique(edges, axis=0, return_counts=True)
    return {"edges": int(len(counts)), "boundaryEdges": int((counts == 1).sum()),
            "nonManifoldEdges": int((counts > 2).sum()), "collapsedTriangles": int((~live).sum())}


def triangle_components(TW: np.ndarray) -> np.ndarray:
    """Component label per triangle: triangles sharing a welded vertex are one shell."""
    count = int(TW.max()) + 1 if len(TW) else 0
    labels = components(count, np.concatenate([TW[:, [0, 1]], TW[:, [1, 2]]]))
    return labels[TW[:, 0]]


def rasterize(UV: np.ndarray, size: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Texel centres covered by the UV triangles, on a size x size grid with v up (row 0 is v = 0).

    Returns (owner, bary, cover): owner[y, x] is the last triangle covering the texel centre or -1, bary[y, x]
    its barycentric weights there, cover[y, x] how many triangles cover it (2 or more is UV overlap)."""
    owner = np.full((size, size), -1, dtype=np.int32)
    bary = np.zeros((size, size, 3), dtype=np.float32)
    cover = np.zeros((size, size), dtype=np.uint16)
    P = np.asarray(UV, dtype=np.float64) * size - 0.5  # texel index space: centre of texel i is i
    lo = np.clip(np.ceil(P.min(axis=1)).astype(np.int64), 0, size)
    hi = np.clip(np.floor(P.max(axis=1)).astype(np.int64) + 1, 0, size)
    det = ((P[:, 1, 0] - P[:, 0, 0]) * (P[:, 2, 1] - P[:, 0, 1]) - (P[:, 2, 0] - P[:, 0, 0]) * (P[:, 1, 1] - P[:, 0, 1]))
    for t in np.nonzero((np.abs(det) > 1e-12) & (hi[:, 0] > lo[:, 0]) & (hi[:, 1] > lo[:, 1]))[0]:
        x0, y0, x1, y1 = lo[t, 0], lo[t, 1], hi[t, 0], hi[t, 1]
        xs = np.arange(x0, x1, dtype=np.float64)[None, :]
        ys = np.arange(y0, y1, dtype=np.float64)[:, None]
        a, b, c = P[t]
        w1 = ((xs - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (ys - a[1])) / det[t]
        w2 = ((b[0] - a[0]) * (ys - a[1]) - (xs - a[0]) * (b[1] - a[1])) / det[t]
        w0 = 1.0 - w1 - w2
        inside = (w0 >= 0) & (w1 >= 0) & (w2 >= 0)
        if not inside.any():
            continue
        block = (slice(y0, y1), slice(x0, x1))
        cover[block] += inside
        owner[block][inside] = t
        bary[block][inside] = np.stack([w0, w1, w2], axis=-1)[inside]
    return owner, bary, cover


def interpolate(owner: np.ndarray, bary: np.ndarray, corners: np.ndarray) -> np.ndarray:
    """Per-texel value of a per-corner attribute corners (m,3,k); zero where no triangle covers."""
    out = np.zeros(owner.shape + (corners.shape[-1],), dtype=np.float32)
    hit = owner >= 0
    out[hit] = np.einsum("pc,pck->pk", bary[hit], corners[owner[hit]])
    return out


def uv_islands(TW: np.ndarray, UV: np.ndarray) -> int:
    """UV islands: triangles joined where they share a welded vertex at the same UV coordinate."""
    keys = np.concatenate([TW.reshape(-1, 1).astype(np.float64), np.round(UV.reshape(-1, 2) * 65536.0)], axis=1)
    _, ids = np.unique(keys, axis=0, return_inverse=True)
    ids = ids.reshape(-1, 3)
    labels = components(int(ids.max()) + 1, np.concatenate([ids[:, [0, 1]], ids[:, [1, 2]]]))
    return int(len(np.unique(labels[ids[:, 0]])))


def weighted_quantile(values: np.ndarray, weights: np.ndarray, q: float) -> float:
    order = np.argsort(values)
    cumulative = np.cumsum(weights[order])
    return float(values[order][min(np.searchsorted(cumulative, q * cumulative[-1]), len(values) - 1)])


def winding_against(V: np.ndarray, T: np.ndarray, CN: np.ndarray) -> np.ndarray:
    """True for each triangle whose corner order faces away from its own shading normals CN (m,3,3): the
    triangle is drawn from behind, and a single-sided material culls it."""
    a, b, c = V[T[:, 0]], V[T[:, 1]], V[T[:, 2]]
    return (np.cross(b - a, c - a) * CN.sum(axis=1)).sum(axis=1) < 0


def audit(V: np.ndarray, T: np.ndarray, UV: np.ndarray | None, texture_size: int = 0,
          weld_fraction: float = 1e-5, raster: int = 1024, CN: np.ndarray | None = None) -> dict:
    """The measurements a polish pass is judged by. Lengths are in the mesh's own units.

    Topology is counted after welding positions within weld_fraction of the bounding diagonal. UV overlap is
    the share of covered texels (on a raster x raster grid) that more than one triangle covers. Texel density is
    texels per unit length for a texture_size texture, area-weighted over triangles; its spread is p95 / p5.
    With CN, the per-corner shading normals, windingAgainstNormals counts triangles wound away from them, and
    uvMirroredTriangles counts triangles whose texture reads mirrored on the surface as shaded: negative UV
    area on a triangle wound with its normals, or positive on one wound against them. Without CN the winding is
    taken as right, so uvMirroredTriangles is the triangles of negative UV area."""
    V = np.asarray(V, dtype=np.float64)
    T = np.asarray(T, dtype=np.int64)
    extent = V.max(axis=0) - V.min(axis=0) if len(V) else np.zeros(3)
    diagonal = float(np.linalg.norm(extent))
    areas = triangle_areas(V, T)
    ids, TW = weld(V, T, diagonal * weld_fraction)
    report = {"triangles": int(len(T)), "vertices": int(len(V)), "weldedVertices": int(ids.max()) + 1 if len(V) else 0,
              "extent": [round(float(x), 6) for x in extent], "surfaceArea": float(areas.sum()),
              "degenerateTriangles": int((areas <= 1e-14 * diagonal * diagonal).sum())}
    report.update(edge_census(TW))
    against = winding_against(V, T, np.asarray(CN, dtype=np.float64)) & (areas > 0) if CN is not None else np.zeros(len(T), dtype=bool)
    if CN is not None:
        report["windingAgainstNormals"] = int(against.sum())
    shells = triangle_components(TW)
    _, shell_sizes = np.unique(shells, return_counts=True)
    report["shells"] = int(len(shell_sizes))
    report["shellTriangles"] = sorted((int(s) for s in shell_sizes), reverse=True)[:12]
    if UV is None:
        return report
    UV = np.asarray(UV, dtype=np.float64)
    signed = 0.5 * ((UV[:, 1, 0] - UV[:, 0, 0]) * (UV[:, 2, 1] - UV[:, 0, 1])
                    - (UV[:, 2, 0] - UV[:, 0, 0]) * (UV[:, 1, 1] - UV[:, 0, 1]))
    _, _, cover = rasterize(UV, raster)
    covered = int((cover > 0).sum())
    report.update({
        "uvIslands": uv_islands(TW, UV),
        "uvMirroredTriangles": int(((signed < 0) ^ against)[np.abs(signed) >= 1e-12].sum()),
        "uvZeroAreaTriangles": int((np.abs(signed) < 1e-12).sum()),
        "uvOutsideUnitTriangles": int(((UV < -1e-6) | (UV > 1 + 1e-6)).any(axis=(1, 2)).sum()),
        "uvCoverage": covered / float(raster * raster),
        "uvOverlap": float((cover > 1).sum()) / covered if covered else 0.0,
    })
    usable = (areas > 0) & (np.abs(signed) > 0)
    if texture_size and usable.any():
        density = np.sqrt(np.abs(signed[usable]) * texture_size * texture_size / areas[usable])
        p5, p50, p95 = (weighted_quantile(density, areas[usable], q) for q in (0.05, 0.5, 0.95))
        report.update({"texelDensityMedian": p50, "texelDensityP5": p5, "texelDensityP95": p95,
                       "texelDensitySpread": p95 / p5 if p5 > 0 else float("inf")})
    return report


# --- orientation -----------------------------------------------------------------------------------------

def principal_frame(V: np.ndarray, T: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(centre, R): the area-weighted centroid and a right-handed rotation whose rows are the principal axes,
    longest first. R @ (p - centre) puts the longest axis on x, the shortest on z."""
    a, b, c = V[T[:, 0]], V[T[:, 1]], V[T[:, 2]]
    areas = triangle_areas(V, T)
    mids = (a + b + c) / 3.0
    centre = (mids * areas[:, None]).sum(axis=0) / areas.sum()
    d = mids - centre
    _, vectors = np.linalg.eigh((d * areas[:, None]).T @ d)
    R = vectors[:, ::-1].T.copy()
    if np.linalg.det(R) < 0:
        R[2] *= -1
    return centre, R


def mirror_error(V: np.ndarray, axis: int, samples: int = 800, seed: int = 0) -> float:
    """How far the point set is from mirror-symmetric across the plane axis = 0: the mean distance from a
    mirrored sample to its nearest original, as a fraction of the bounding diagonal. 0 is a perfect mirror."""
    rng = np.random.default_rng(seed)
    pick = V[rng.choice(len(V), size=min(samples, len(V)), replace=False)]
    mirrored = pick.copy()
    mirrored[:, axis] *= -1
    base = V[rng.choice(len(V), size=min(4 * samples, len(V)), replace=False)]
    nearest = np.sqrt(((mirrored[:, None, :] - base[None, :, :]) ** 2).sum(axis=2).min(axis=1))
    return float(nearest.mean() / np.linalg.norm(V.max(axis=0) - V.min(axis=0)))


# --- parts -----------------------------------------------------------------------------------------------

def face_adjacency(TW: np.ndarray) -> np.ndarray:
    """Pairs (k,2) of triangles that share a welded edge (each manifold edge once; an edge of three or more
    triangles joins them in a chain)."""
    count = len(TW)
    edges = np.sort(np.concatenate([TW[:, [0, 1]], TW[:, [1, 2]], TW[:, [2, 0]]]), axis=1)
    face = np.tile(np.arange(count), 3)
    order = np.lexsort((edges[:, 1], edges[:, 0]))
    edges, face = edges[order], face[order]
    same = (edges[1:] == edges[:-1]).all(axis=1)
    return np.stack([face[:-1][same], face[1:][same]], axis=1)


def crease_costs(V: np.ndarray, T: np.ndarray, pairs: np.ndarray, crease_cost: float) -> np.ndarray:
    """Cost of stepping between two adjacent triangles: the distance between their centroids as a fraction of
    the bounding diagonal, plus crease_cost times the square of how concave the fold between them is (0 flat
    or convex, 1 a fold back on itself). A sharp concave crease is where one part of a fused skin meets another;
    the square keeps the gentle concavity of a bowl, many small folds, far cheaper than one such crease."""
    a, b, c = V[T[:, 0]], V[T[:, 1]], V[T[:, 2]]
    normal = np.cross(b - a, c - a)
    normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-30)
    centre = (a + b + c) / 3.0
    diagonal = np.linalg.norm(V.max(axis=0) - V.min(axis=0))
    i, j = pairs[:, 0], pairs[:, 1]
    step = centre[j] - centre[i]
    angle = np.arccos(np.clip((normal[i] * normal[j]).sum(axis=1), -1.0, 1.0)) / np.pi
    concave = ((step * normal[i]).sum(axis=1) - (step * normal[j]).sum(axis=1)) > 0
    return np.linalg.norm(step, axis=1) / diagonal + crease_cost * np.where(concave, angle * angle, 0.0)


def grow_parts(count: int, pairs: np.ndarray, costs: np.ndarray, seeds: list[tuple[int, int]]) -> tuple[np.ndarray, np.ndarray]:
    """(part, cost) per triangle: each triangle joins the seed it is cheapest to walk to, at that cost; part is
    -1 and cost infinite where no seed reaches. seeds are (triangle, part) and several seeds may name one part."""
    import heapq

    order = np.argsort(np.concatenate([pairs[:, 0], pairs[:, 1]]), kind="stable")
    source = np.concatenate([pairs[:, 0], pairs[:, 1]])[order]
    target = np.concatenate([pairs[:, 1], pairs[:, 0]])[order].tolist()
    weight = np.concatenate([costs, costs])[order].tolist()
    start = np.searchsorted(source, np.arange(count + 1)).tolist()
    best = [float("inf")] * count
    part = [-1] * count
    heap = []
    for triangle, label in seeds:
        best[triangle], part[triangle] = 0.0, label
        heap.append((0.0, triangle, label))
    heapq.heapify(heap)
    while heap:
        cost, triangle, label = heapq.heappop(heap)
        if cost > best[triangle] or part[triangle] != label:
            continue
        for k in range(start[triangle], start[triangle + 1]):
            other, reach = target[k], cost + weight[k]
            if reach < best[other]:
                best[other], part[other] = reach, label
                heapq.heappush(heap, (reach, other, label))
    return np.asarray(part, dtype=np.int64), np.asarray(best)


def boundary_root(mids: np.ndarray, lengths: np.ndarray) -> np.ndarray:
    """Where a part is rooted: the length-weighted mean of the midpoints of the edges along its cut (zeros when
    it has no cut)."""
    return (mids * lengths[:, None]).sum(axis=0) / lengths.sum() if len(lengths) else np.zeros(3)


def parse_seeds(text: str) -> list[tuple[str, tuple[float, float, float]]]:
    """'hull=0,0,0; pod1=1,0,0.5; pod1=1.2,0,0.4' as [(name, (x, y, z))]; ValueError names the bad entry."""
    seeds = []
    for entry in (piece.strip() for piece in text.split(";")):
        if not entry:
            continue
        name, _, numbers = entry.partition("=")
        values = numbers.split(",")
        try:
            point = tuple(float(v) for v in values)
        except ValueError:
            point = ()
        if not name.strip() or len(point) != 3:
            raise ValueError(f"seed {entry!r} is not name=x,y,z")
        seeds.append((name.strip(), point))
    if not seeds:
        raise ValueError("no seeds given")
    return seeds


# --- baked lighting --------------------------------------------------------------------------------------

def srgb_to_linear(c: np.ndarray) -> np.ndarray:
    return np.where(c <= 0.04045, c / 12.92, ((np.maximum(c, 0.0) + 0.055) / 1.055) ** 2.4)


def linear_to_srgb(c: np.ndarray) -> np.ndarray:
    c = np.clip(c, 0.0, 1.0)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1.0 / 2.4) - 0.055)


def luminance(rgb: np.ndarray) -> np.ndarray:
    return rgb[..., 0] * 0.2126 + rgb[..., 1] * 0.7152 + rgb[..., 2] * 0.0722


def shading_basis(normals: np.ndarray, occlusion: np.ndarray) -> np.ndarray:
    """What baked light can depend on at a surface point: the eight non-constant order-2 spherical harmonics of
    the unit normal (a smooth distant light) and the log of ambient occlusion (0..1, 1 is open sky)."""
    x, y, z = normals[:, 0], normals[:, 1], normals[:, 2]
    return np.stack([x, y, z, x * y, y * z, x * z, x * x - y * y, 3 * z * z - 1,
                     np.log(np.clip(occlusion, 0.02, 1.0))], axis=1)


def chroma_clusters(rgb: np.ndarray, count: int) -> np.ndarray:
    """A cluster per sample by chromaticity alone (r and g as shares of the sum): paint of one hue stays one
    cluster whether lit or shaded, so each cluster can stand for one family of paint."""
    return kmeans((rgb / (rgb.sum(axis=1, keepdims=True) + 1e-4))[:, :2], count)


def fit_shading(log_l: np.ndarray, basis: np.ndarray, clusters: np.ndarray, expectile: float = 0.85,
                rounds: int = 12) -> tuple[np.ndarray, float]:
    """(weights, explained): log luminance = an intercept per cluster + basis @ weights (the light).

    The fit follows the upper envelope of luminance (an expectile regression: samples above the fit weigh
    expectile, samples below weigh 1 - expectile). Within one hue the brightest paint at a given normal and
    occlusion shows how much light the bake put there; darker paint in the same place, such as machinery in a
    crevice of a pale hull, is paint and must not be read as shadow. explained is the share of the
    within-cluster variance of log luminance that the light accounts for: near 0, no baked light was found."""
    count = int(clusters.max()) + 1
    weight = np.ones(len(log_l))

    def demean(values: np.ndarray) -> np.ndarray:
        scaled = values * (weight[:, None] if values.ndim == 2 else weight)
        sums = np.stack([np.bincount(clusters, weights=column, minlength=count) for column in scaled.reshape(len(values), -1).T], axis=1)
        means = sums / np.maximum(np.bincount(clusters, weights=weight, minlength=count), 1e-12)[:, None]
        return values - means[clusters].reshape(values.shape)

    w = np.zeros(basis.shape[1])
    for _ in range(rounds):
        x, y = demean(basis), demean(log_l)
        root = np.sqrt(weight)
        w, *_ = np.linalg.lstsq(x * root[:, None], y * root, rcond=None)
        weight = np.where(y - x @ w > 0, expectile, 1.0 - expectile)
    weight = np.ones(len(log_l))
    x, y = demean(basis), demean(log_l)
    total = float((y * y).sum())
    residual = demean(log_l - basis @ w)
    return w, max(1.0 - float((residual * residual).sum()) / total, 0.0) if total > 0 else 0.0


def lighting_signature(log_l: np.ndarray, normals: np.ndarray, occlusion: np.ndarray, up: int = 2) -> dict:
    """Model-free signs of baked light: how much brighter up-facing surface is than down-facing (a ratio of
    geometric-mean luminance, 1 is none) and how log luminance correlates with ambient occlusion (0 is none)."""
    top, bottom = normals[:, up] > 0.5, normals[:, up] < -0.5
    ratio = float(np.exp(log_l[top].mean() - log_l[bottom].mean())) if top.any() and bottom.any() else 1.0
    spread = float(np.std(occlusion))
    correlation = float(np.corrcoef(log_l, occlusion)[0, 1]) if spread > 1e-6 and np.std(log_l) > 1e-9 else 0.0
    return {"upDownLuminanceRatio": ratio, "occlusionCorrelation": correlation}


def kmeans(features: np.ndarray, count: int, rounds: int = 12, seed: int = 0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    centres = features[rng.choice(len(features), size=count, replace=False)].copy()
    labels = np.zeros(len(features), dtype=np.int64)
    for _ in range(rounds):
        labels = np.argmin(((features[:, None, :] - centres[None, :, :]) ** 2).sum(axis=2), axis=1)
        for k in range(count):
            if (labels == k).any():
                centres[k] = features[labels == k].mean(axis=0)
    return labels


def delight_gain(basis: np.ndarray, weights: np.ndarray, strength: float, max_gain: float) -> np.ndarray:
    """The factor that undoes the fitted light at each sample. Surface the light favoured (the 90th percentile
    of fitted light) is left as it is and shaded surface rises to meet it; nothing changes by more than
    max_gain either way."""
    light = basis @ weights
    return np.clip(np.exp(strength * (np.percentile(light, 90) - light)), 1.0 / max_gain, max_gain)


# --- texture filling -------------------------------------------------------------------------------------

def push_pull(image: np.ndarray, known: np.ndarray) -> np.ndarray:
    """image (h,w,c) with the texels where known is False replaced by a smooth blend of the known texels around
    them (push-pull: average down a pyramid, fill up from the coarser level). Known texels are returned as given."""
    h, w = known.shape
    if known.all() or not known.any() or min(h, w) < 2:
        return image.copy()
    value = np.where(known[..., None], image, 0.0).astype(np.float32)
    mass = known.astype(np.float32)
    h2, w2 = (h + 1) // 2, (w + 1) // 2
    padded_v = np.zeros((h2 * 2, w2 * 2, image.shape[2]), dtype=np.float32)
    padded_m = np.zeros((h2 * 2, w2 * 2), dtype=np.float32)
    padded_v[:h, :w], padded_m[:h, :w] = value, mass
    small_m = padded_m.reshape(h2, 2, w2, 2).sum(axis=(1, 3))
    small_v = padded_v.reshape(h2, 2, w2, 2, -1).sum(axis=(1, 3)) / np.maximum(small_m, 1e-9)[..., None]
    filled = push_pull(small_v, small_m > 0)
    up = np.repeat(np.repeat(filled, 2, axis=0), 2, axis=1)[:h, :w]
    return np.where(known[..., None], image, up).astype(image.dtype)


def box_blur(image: np.ndarray, radius: int) -> np.ndarray:
    """Mean over a (2 radius + 1) square, edges clamped; image is (h,w) or (h,w,c)."""
    if radius <= 0:
        return image.copy()
    out = image.astype(np.float64)
    for axis in (0, 1):
        pad = [(0, 0)] * out.ndim
        pad[axis] = (radius + 1, radius)
        summed = np.cumsum(np.pad(out, pad, mode="edge"), axis=axis)
        n = out.shape[axis]
        upper = np.take(summed, np.arange(2 * radius + 1, 2 * radius + 1 + n), axis=axis)
        lower = np.take(summed, np.arange(0, n), axis=axis)
        out = (upper - lower) / (2 * radius + 1)
    return out.astype(image.dtype)


def dilate(mask: np.ndarray, steps: int) -> np.ndarray:
    out = mask.copy()
    for _ in range(steps):
        grown = out.copy()
        grown[1:, :] |= out[:-1, :]
        grown[:-1, :] |= out[1:, :]
        grown[:, 1:] |= out[:, :-1]
        grown[:, :-1] |= out[:, 1:]
        out = grown
    return out


def marking_mask(rgb: np.ndarray, region: np.ndarray, tolerance: float, grow: int) -> np.ndarray:
    """Texels inside region whose colour is further than tolerance (Euclidean, in the image's own 0..1 values)
    from the region's median colour, grown by grow texels within the region: the ink on a painted panel."""
    if not region.any():
        return np.zeros(region.shape, dtype=bool)
    background = np.median(rgb[region], axis=0)
    ink = region & (np.linalg.norm(rgb - background, axis=-1) > tolerance)
    return dilate(ink, grow) & region
