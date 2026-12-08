"""Quick offline previews (matplotlib, optional dependency). Not the app UI (that is A10/A11)."""
from __future__ import annotations

import numpy as np

from .frames import from_solver


def render_png(model, positions, face_values, path, title="", vmax=None, elev=22, azim=-60):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection

    X = from_solver(positions)
    tri = X[model.faces]
    vals = np.asarray(face_values, np.float64)
    vmax = vmax or max(np.percentile(vals, 99), 1e-9)
    cmap = plt.get_cmap("viridis")
    fig = plt.figure(figsize=(8, 5.4), dpi=110)
    ax = fig.add_subplot(111, projection="3d")
    pc = Poly3DCollection(tri, facecolors=cmap(np.clip(vals / vmax, 0, 1)), edgecolors="none", linewidths=0)
    ax.add_collection3d(pc)
    lo, hi = X.min(0), X.max(0)
    c, r = 0.5 * (lo + hi), 0.55 * (hi - lo).max()
    ax.set_xlim(c[0] - r, c[0] + r)
    ax.set_ylim(c[1] - r, c[1] + r)
    ax.set_zlim(max(lo[2], c[2] - r), max(lo[2], c[2] - r) + 2 * r)
    ax.view_init(elev=elev, azim=azim)
    ax.set_axis_off()
    sm = plt.cm.ScalarMappable(cmap=cmap, norm=plt.Normalize(0, vmax))
    fig.colorbar(sm, ax=ax, shrink=0.6, label="max principal tension [N/m]")
    ax.set_title(title, fontsize=10)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def write_obj(model, positions, path):
    X = from_solver(positions)
    with open(path, "w") as f:
        f.write("# pneuma frame (Z-up, metres)\n")
        np.savetxt(f, X, fmt="v %.6f %.6f %.6f")
        np.savetxt(f, model.faces + 1, fmt="f %d %d %d")
