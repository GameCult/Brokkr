"""The arithmetic of the rig builder: numpy only, no bpy, so every rule here is tested without Blender.

A mesh is welded positions V (n,3) and unique edges E (k,2) of the welded graph (mesh polish's weld, so a vertex
split at a UV seam is one vertex here). Skin weights are (idx, w): four bone indices and four weights per vertex.

Tendril extraction is a level-set walk from a thick body: every vertex gets a geodesic distance from the body,
the distance is cut into bands, each band into connected rings, and a ring is one joint at its centroid whose
parent is the ring one band nearer. Each tree's root-to-deepest-leaf path is one spring; the rest of the tree
rides the path rigidly.
"""
from __future__ import annotations

import heapq
from types import SimpleNamespace

import numpy as np
from brokkr_mesh_polish.core import components


# --- graph -----------------------------------------------------------------------------------------------

def welded_edges(TW: np.ndarray) -> np.ndarray:
    """Unique edges (k,2), low id first, of the welded triangles; triangles that collapsed in the weld add none."""
    live = (TW[:, 0] != TW[:, 1]) & (TW[:, 1] != TW[:, 2]) & (TW[:, 0] != TW[:, 2])
    tw = TW[live]
    return np.unique(np.sort(np.concatenate([tw[:, [0, 1]], tw[:, [1, 2]], tw[:, [2, 0]]]), axis=1), axis=0)


def graph(V: np.ndarray, E: np.ndarray) -> tuple[list, list, list]:
    """Adjacency in compressed rows: (start, target, length); the neighbours of v are target[start[v]:start[v + 1]]."""
    length = np.linalg.norm(V[E[:, 0]] - V[E[:, 1]], axis=1)
    source = np.concatenate([E[:, 0], E[:, 1]])
    order = np.argsort(source, kind="stable")
    return (np.searchsorted(source[order], np.arange(len(V) + 1)).tolist(),
            np.concatenate([E[:, 1], E[:, 0]])[order].tolist(), np.concatenate([length, length])[order].tolist())


def dijkstra(g: tuple, sources: np.ndarray, limit: float = float("inf")) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(distance, predecessor, origin) over the edge graph from several sources; distance is inf, predecessor
    and origin -1, where no source reaches within limit."""
    start, target, length = g
    n = len(start) - 1
    best = [float("inf")] * n
    pred = [-1] * n
    origin = [-1] * n
    heap = []
    for s in sources.tolist():
        best[s], origin[s] = 0.0, s
        heap.append((0.0, s))
    heapq.heapify(heap)
    while heap:
        cost, u = heapq.heappop(heap)
        if cost > best[u]:
            continue
        for k in range(start[u], start[u + 1]):
            w, reach = target[k], cost + length[k]
            if reach < best[w] and reach <= limit:
                best[w], pred[w], origin[w] = reach, u, origin[u]
                heapq.heappush(heap, (reach, w))
    return np.asarray(best), np.asarray(pred, dtype=np.int64), np.asarray(origin, dtype=np.int64)


# --- weights ---------------------------------------------------------------------------------------------

def top4(W: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(idx, w) of a dense weight matrix (n,bones): the four heaviest per vertex, normalised to sum 1."""
    keep = min(4, W.shape[1])
    idx = np.argsort(-W, axis=1, kind="stable")[:, :keep]
    w = np.take_along_axis(W, idx, axis=1)
    total = w.sum(axis=1, keepdims=True)
    w = np.where(total > 0, w / np.maximum(total, 1e-30), 0.0)
    if keep < 4:
        idx, w = np.pad(idx, ((0, 0), (0, 4 - keep))), np.pad(w, ((0, 0), (0, 4 - keep)))
    return idx, w


def axial_weights(u: np.ndarray, knots: np.ndarray) -> np.ndarray:
    """(n, len(knots)): bone i weighs 1 at knot i and falls linearly to 0 at knot i + 1, where bone i + 1 takes over;
    before the first knot and past the last, one bone. knots increase."""
    count = len(knots)
    W = np.zeros((len(u), count))
    at = np.clip(np.searchsorted(knots, u, side="right") - 1, 0, count - 1)
    nxt = np.minimum(at + 1, count - 1)
    span = knots[nxt] - knots[at]
    t = np.where(span > 0, np.clip((u - knots[at]) / np.where(span > 0, span, 1.0), 0.0, 1.0), 0.0)
    rows = np.arange(len(u))
    W[rows, at] += 1.0 - t
    W[rows, nxt] += t
    return W


def smooth(W: np.ndarray, E: np.ndarray, rounds: int) -> np.ndarray:
    """Laplacian rounds over the vertex graph: each vertex takes half its own weights and half its neighbours' mean."""
    degree = np.maximum(np.bincount(E.reshape(-1), minlength=len(W)), 1)[:, None]
    for _ in range(rounds):
        near = np.zeros_like(W)
        np.add.at(near, E[:, 0], W[E[:, 1]])
        np.add.at(near, E[:, 1], W[E[:, 0]])
        W = 0.5 * W + 0.5 * near / degree
    return W


def spine_points(V: np.ndarray, axis: np.ndarray, count: int) -> tuple[np.ndarray, np.ndarray, float]:
    """(joints (count + 1,3), u, length): count equal bones from the head end (the far end along axis) to the tail
    end, each joint centred on the median of the vertices around it; u is every vertex's distance from the head
    end along axis, length the extent."""
    a = V @ axis
    head, tail = float(a.max()), float(a.min())
    u = head - a
    length = head - tail
    step = length / count
    side = V - np.outer(a, axis)
    joints = np.empty((count + 1, 3))
    for i in range(count + 1):
        near = np.abs(u - i * step) <= step
        joints[i] = axis * (head - i * step) + (np.median(side[near], axis=0) if near.any() else 0.0)
    return joints, u, length


def cut_edges(V: np.ndarray, TW: np.ndarray, part: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """The welded edges whose two triangles lie in different parts: (part a, part b, midpoint, length)."""
    count = len(TW)
    edges = np.sort(np.concatenate([TW[:, [0, 1]], TW[:, [1, 2]], TW[:, [2, 0]]]), axis=1)
    face = np.tile(np.arange(count), 3)
    order = np.lexsort((edges[:, 1], edges[:, 0]))
    edges, face = edges[order], face[order]
    same = (edges[1:] == edges[:-1]).all(axis=1)
    i, j, e = face[:-1][same], face[1:][same], edges[:-1][same]
    cut = part[i] != part[j]
    e = e[cut]
    return part[i][cut], part[j][cut], (V[e[:, 0]] + V[e[:, 1]]) / 2.0, np.linalg.norm(V[e[:, 0]] - V[e[:, 1]], axis=1)


# --- tendril extraction ----------------------------------------------------------------------------------

def body_region(g: tuple, E: np.ndarray, sd: np.ndarray, tau: float, dilate: float) -> np.ndarray:
    """The body: the largest connected set of vertices whose shape diameter is at least tau (a vertex in an open
    sheet reads 0 and is thin), grown geodesically by dilate."""
    n = len(sd)
    thick = sd >= tau
    if not thick.any():
        raise ValueError("no vertex is thicker than tau: lower tau")
    label = components(n, E[thick[E[:, 0]] & thick[E[:, 1]]])
    body = thick & (label == np.bincount(label[thick], minlength=n).argmax())
    if dilate > 0:
        body = np.isfinite(dijkstra(g, np.flatnonzero(body), dilate)[0])
    return body


def extract(V: np.ndarray, E: np.ndarray, sd: np.ndarray, tau: float, band: float, dilate: float,
            fold_bands: float, min_joints: int) -> SimpleNamespace:
    """Rings, the joint tree and the chains. tau, band and dilate are lengths.

    Returns: body, d (distance from the body), origin (nearest body vertex), ring (per vertex, -1 off the rings),
    and per ring: parent (-1 touches the body), band, centroid, dist (mean distance), size, tree, on_main, fork
    (the main-path ring a branch ring rides), index (position on its main path). chains is a list of
    SimpleNamespace(tree, rings, folded): rings is the main path, root first; a tree whose farthest vertex is
    within fold_bands bands of the body, or whose main path has fewer than min_joints rings, is folded
    (a vein lying on the body)."""
    n = len(V)
    g = graph(V, E)
    body = body_region(g, E, sd, tau, dilate)
    d, pred, origin = dijkstra(g, np.flatnonzero(body))
    free = ~body & np.isfinite(d)
    band_of = np.where(free, np.floor(d / band), -1).astype(np.int64)
    same = free[E[:, 0]] & free[E[:, 1]] & (band_of[E[:, 0]] == band_of[E[:, 1]])
    label = components(n, E[same])
    ids = np.unique(label[free])
    ring = np.full(n, -1, dtype=np.int64)
    ring[free] = np.searchsorted(ids, label[free])
    R = len(ids)
    r = ring[free]
    size = np.bincount(r, minlength=R)
    centroid = np.stack([np.bincount(r, weights=V[free][:, k], minlength=R) for k in range(3)], axis=1) / np.maximum(size, 1)[:, None]
    dist = np.bincount(r, weights=d[free], minlength=R) / np.maximum(size, 1)
    ring_band = np.zeros(R, dtype=np.int64)
    ring_band[r] = band_of[free]
    far = np.zeros(R)
    np.maximum.at(far, r, d[free])
    # a ring hangs from the ring its nearest vertex was reached through: one band nearer, or the body
    near = np.flatnonzero(free)
    near = near[np.lexsort((near, d[near], ring[near]))]
    first = near[np.unique(ring[near], return_index=True)[1]]
    up = pred[first]
    parent = np.where(body[up], -1, ring[up])
    # the main path of each tree: at each ring the child with the tallest subtree (then the most vertices, then the lowest id)
    order = np.argsort(-ring_band, kind="stable")
    height = np.ones(R, dtype=np.int64)
    main = np.full(R, -1, dtype=np.int64)
    for c in order.tolist():
        if main[c] >= 0:
            height[c] = 1 + height[main[c]]
        p = parent[c]
        if p >= 0 and (main[p] < 0 or (height[c], size[c], -c) > (height[main[p]], size[main[p]], -main[p])):
            main[p] = c
    tree = np.arange(R)
    on_main = np.zeros(R, dtype=bool)
    fork = np.arange(R)
    index = np.zeros(R, dtype=np.int64)
    for c in order[::-1].tolist():
        p = parent[c]
        if p < 0:
            on_main[c] = True
            continue
        tree[c] = tree[p]
        on_main[c] = on_main[p] and main[p] == c
        fork[c] = c if on_main[c] else fork[p]
        index[c] = index[p] + 1 if on_main[c] else 0
    reach = np.zeros(R)
    np.maximum.at(reach, tree, far)
    chains = []
    for root in np.flatnonzero(parent < 0).tolist():
        path = [root]
        while main[path[-1]] >= 0:
            path.append(int(main[path[-1]]))
        chains.append(SimpleNamespace(tree=root, rings=path, folded=bool(reach[root] <= fold_bands * band or len(path) < min_joints)))
    return SimpleNamespace(body=body, d=d, pred=pred, origin=origin, ring=ring, parent=parent, band=ring_band, centroid=centroid,
                           dist=dist, size=size, tree=tree, on_main=on_main, fork=fork, index=index, chains=chains)


def plan(V: np.ndarray, sd: np.ndarray, found: SimpleNamespace, band: float) -> list[SimpleNamespace]:
    """The springs: for each kept chain its joints (a ring's centroid each, then the tip at the leaf ring's
    farthest vertex), the distance of each from the body, the median shape diameter of each ring, and the
    vertex of the body the chain's first ring leaves from. The tip stands at least a quarter band from the last
    ring's centroid."""
    out = []
    for chain in found.chains:
        if chain.folded:
            continue
        rings = chain.rings
        pos = [found.centroid[r] for r in rings]
        dist = [float(found.dist[r]) for r in rings]
        leaf = np.flatnonzero(found.ring == rings[-1])
        tip = leaf[np.argmax(found.d[leaf])]
        tip_pos, tip_dist = V[tip].copy(), float(found.d[tip])
        gap = 0.25 * band
        if np.linalg.norm(tip_pos - pos[-1]) < gap:
            way = pos[-1] - (pos[-2] if len(pos) > 1 else V[found.origin[leaf[0]]])
            way = way / np.linalg.norm(way) if np.linalg.norm(way) > 0 else np.array([0.0, 0.0, 1.0])
            tip_pos, tip_dist = pos[-1] + way * gap, max(tip_dist, dist[-1] + gap)
        hit = [float(np.median(sd[found.ring == r])) for r in rings] + [float(np.median(sd[leaf]))]
        out.append(SimpleNamespace(tree=chain.tree, rings=rings, pos=np.array(pos + [tip_pos]), dist=np.array(dist + [tip_dist]),
                                   sd=np.array(hit), anchor=np.unique(found.origin[found.ring == rings[0]])))
    return out


def tendril_weights(V: np.ndarray, E: np.ndarray, found: SimpleNamespace, springs: list, body_idx: np.ndarray,
                    body_w: np.ndarray, bodies: int, band: float, blend: float) -> tuple[np.ndarray, np.ndarray, list]:
    """(idx, w, start): skin weights over bodies body bones then every spring's bones, spring c owning bones
    start[c] .. start[c] + len(pos) - 1 (its rings, then the tip).

    A vertex on a spring's main path, at distance x from the body, takes bone k, the last joint at or before x,
    blending linearly from bone k - 1 over blend bands from joint k (a joint's distance is its ring's mean);
    a branch ring rides the main-path bone at its fork; a vertex within blend bands of the body takes the body
    weights of its nearest body vertex in the complement; a folded vein takes those body weights; a vertex the
    distance never reaches takes, per shell, the nearest spring bone."""
    n = len(V)
    start, at = [], bodies
    for s in springs:
        start.append(at)
        at += len(s.pos)
    chain_of = {s.tree: c for c, s in enumerate(springs)}
    ring_joint = {}  # ring -> (spring, joint index) on the main path
    for c, s in enumerate(springs):
        for k, r in enumerate(s.rings):
            ring_joint[r] = (c, k)
    reach = blend * band
    out = [None] * n
    for v in range(n):
        if found.body[v]:
            out[v] = {int(b): float(w) for b, w in zip(body_idx[v], body_w[v]) if w > 0}
            continue
        r = found.ring[v]
        if r < 0:
            continue
        near = int(found.origin[v])
        c = chain_of.get(int(found.tree[r]))
        if c is None:
            out[v] = {int(b): float(w) for b, w in zip(body_idx[near], body_w[near]) if w > 0}
            continue
        s = springs[c]
        if found.on_main[r]:
            k = int(np.searchsorted(s.dist, found.d[v], side="right")) - 1
            if k <= 0:
                mix = {start[c]: 1.0}
            else:
                t = min((found.d[v] - s.dist[k]) / reach, 1.0) if reach > 0 else 1.0
                mix = {start[c] + k: t, **({start[c] + k - 1: 1.0 - t} if k > 0 and t < 1.0 else {})}
        else:
            mix = {start[c] + ring_joint[int(found.fork[r])][1]: 1.0}
        share = min(found.d[v] / reach, 1.0) if reach > 0 else 1.0
        row = {b: w * share for b, w in mix.items()}
        if share < 1.0:
            for b, w in zip(body_idx[near], body_w[near]):
                row[int(b)] = row.get(int(b), 0.0) + float(w) * (1.0 - share)
        out[v] = row
    lost = [v for v in range(n) if out[v] is None]
    if lost:
        lost = np.asarray(lost)
        bone_pos = np.concatenate([s.pos for s in springs]) if springs else np.zeros((0, 3))
        bone_id = np.concatenate([start[c] + np.arange(len(s.pos)) for c, s in enumerate(springs)]) if springs else np.zeros(0, dtype=int)
        pairs = E[np.isin(E[:, 0], lost) & np.isin(E[:, 1], lost)]
        shell = components(n, pairs)
        for label in np.unique(shell[lost]):
            members = lost[shell[lost] == label]
            if len(bone_pos):
                bone = int(bone_id[np.argmin(np.linalg.norm(bone_pos - V[members].mean(axis=0), axis=1))])
                for v in members.tolist():
                    out[v] = {bone: 1.0}
            else:
                for v in members.tolist():
                    out[v] = {int(b): float(w) for b, w in zip(body_idx[v], body_w[v]) if w > 0}
    idx, w = np.zeros((n, 4), dtype=np.int64), np.zeros((n, 4))
    for v, row in enumerate(out):
        top = sorted(row.items(), key=lambda item: (-item[1], item[0]))[:4]
        total = sum(x for _, x in top)
        for slot, (b, x) in enumerate(top):
            idx[v, slot], w[v, slot] = b, x / total
    return idx, w, start


# --- colliders -------------------------------------------------------------------------------------------

def segment_distance(P: np.ndarray, a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Distance from each point of P (k,3) to the segment a-b (a point when a == b)."""
    ab = b - a
    along = np.clip(((P - a) @ ab) / max(float(ab @ ab), 1e-30), 0.0, 1.0)
    return np.linalg.norm(P - (a + along[:, None] * ab), axis=1)


def capsule_radius(V: np.ndarray, head: np.ndarray, tail: np.ndarray, scale: float) -> float:
    """The median distance from the axis head-tail of the vertices that project onto it, times scale (0 if none)."""
    ab = tail - head
    t = ((V - head) @ ab) / max(float(ab @ ab), 1e-30)
    on = (t >= 0.0) & (t <= 1.0)
    return float(np.median(segment_distance(V[on], head, tail)) * scale) if on.any() else 0.0


def sphere_fit(V: np.ndarray, scale: float) -> tuple[np.ndarray, float]:
    """(centre, radius): the centroid of the vertices and the median distance from it, times scale."""
    centre = V.mean(axis=0)
    return centre, float(np.median(np.linalg.norm(V - centre, axis=1)) * scale)


def clear_radius(radius: float, joints: np.ndarray, hit: np.ndarray, a: np.ndarray, b: np.ndarray) -> float:
    """radius shrunk until every joint (k,3) stands at least its hit radius outside the capsule a-b (a sphere when a == b)."""
    if not len(joints):
        return radius
    return min(radius, float((segment_distance(joints, a, b) - hit).min()))


# --- spring parameters -----------------------------------------------------------------------------------

def joint_params(sd: np.ndarray, stiffness: float, tip_ratio: float, hit_scale: float) -> tuple[np.ndarray, np.ndarray]:
    """(stiffness, hit radius) per joint of a spring whose joints' median shape diameters are sd: stiffness tapers
    linearly from the root's value to tip_ratio times it at the tip; the hit radius is half the diameter times hit_scale."""
    last = len(sd) - 1
    return stiffness * (1.0 + (tip_ratio - 1.0) * np.arange(last + 1) / last), 0.5 * np.asarray(sd) * hit_scale


# --- seeds and gauges ------------------------------------------------------------------------------------

def seed_triangle(centroid: np.ndarray, solid: np.ndarray, point: np.ndarray) -> int:
    """The triangle nearest point among the solid ones (all of them when none is solid)."""
    pool = np.flatnonzero(solid) if solid.any() else np.arange(len(centroid))
    return int(pool[np.argmin(((centroid[pool] - np.asarray(point)) ** 2).sum(axis=1))])


def chain_gauges(found: SimpleNamespace, E: np.ndarray, kept: list, count: int) -> dict:
    """What a rig looks like from outside: the share of the mesh on kept chains, the biggest chain's share, and the
    mesh edges joining two different kept chains. kept are the trees of the chains that are not folded."""
    ring = np.maximum(found.ring, 0)
    tree = np.where(found.ring >= 0, found.tree[ring] if len(found.tree) else -1, -1)
    mine = np.isin(tree, kept) & (found.ring >= 0)
    a, b = tree[E[:, 0]], tree[E[:, 1]]
    return {"chainVertexShare": float(mine.sum() / max(count, 1)),
            "largestChainShare": float(np.bincount(tree[mine]).max() / max(count, 1)) if mine.any() else 0.0,
            "fusedContacts": int((np.isin(a, kept) & np.isin(b, kept) & (a != b)).sum())}


def shrink_fraction(before: float, after: float) -> float:
    """How much of a collider's radius a shrink took: 0 none, 1 all."""
    return 1.0 - max(after, 0.0) / before
