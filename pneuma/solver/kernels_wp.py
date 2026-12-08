"""Warp kernels for the Vertex Block Descent (VBD) backend.

Must live in a real .py file (Warp JIT requirement, PLAN §8.3). Formulas are documented in
``pneuma/energy/reference.py`` and checked against it by tests.
"""
import warp as wp

R_GAS = wp.constant(8.314462618)


@wp.kernel
def predict(x: wp.array(dtype=wp.vec3), v: wp.array(dtype=wp.vec3), x_prev: wp.array(dtype=wp.vec3),
            y: wp.array(dtype=wp.vec3), pinned: wp.array(dtype=wp.int32), pin_pos: wp.array(dtype=wp.vec3),
            gravity: wp.vec3, h: float):
    i = wp.tid()
    xi = x[i]
    x_prev[i] = xi
    if pinned[i] != 0:
        x[i] = pin_pos[i]
        y[i] = pin_pos[i]
        return
    yi = xi + h * v[i] + (h * h) * gravity
    y[i] = yi
    x[i] = yi


@wp.kernel
def update_velocity(x: wp.array(dtype=wp.vec3), x_prev: wp.array(dtype=wp.vec3),
                    v: wp.array(dtype=wp.vec3), inv_h: float, damp: float):
    i = wp.tid()
    v[i] = (x[i] - x_prev[i]) * (inv_h * damp)


@wp.kernel
def chamber_volume(x: wp.array(dtype=wp.vec3), faces: wp.array(dtype=wp.vec3i),
                   face_ch: wp.array(dtype=wp.vec2i), face_sign: wp.array(dtype=wp.vec2),
                   V: wp.array(dtype=wp.float64), area: wp.array(dtype=float)):
    f = wp.tid()
    c = face_ch[f]
    if c[0] < 0:
        return
    t = faces[f]
    vf = wp.float64(wp.dot(x[t[0]], wp.cross(x[t[1]], x[t[2]])) / 6.0)
    af = 0.5 * wp.length(wp.cross(x[t[1]] - x[t[0]], x[t[2]] - x[t[0]]))
    s = face_sign[f]
    wp.atomic_add(V, c[0], wp.float64(s[0]) * vf)
    wp.atomic_add(area, c[0], af)
    if c[1] >= 0:
        wp.atomic_add(V, c[1], wp.float64(s[1]) * vf)
        wp.atomic_add(area, c[1], af)


@wp.kernel
def chamber_pressure(n: wp.array(dtype=wp.float64), T: wp.array(dtype=wp.float64),
                     V: wp.array(dtype=wp.float64), p_atm: float,
                     p_gauge: wp.array(dtype=float), dp: wp.array(dtype=float)):
    c = wp.tid()
    pa = n[c] * wp.float64(8.314462618) * T[c] / V[c]
    p_gauge[c] = float(pa - wp.float64(p_atm))
    dp[c] = float(pa / V[c])          # -dp/dV for the isothermal model (Hessian scale)


@wp.func
def hinge_grad(x0: wp.vec3, x1: wp.vec3, x2: wp.vec3, x3: wp.vec3, loc: int):
    """Returns (theta, d theta / d x_loc). Convention identical to reference.hinge_theta."""
    e = x3 - x2
    el = wp.length(e)
    n1 = wp.cross(x2 - x0, x3 - x0)
    n2 = wp.cross(x3 - x1, x2 - x1)
    l1 = wp.dot(n1, n1)
    l2 = wp.dot(n2, n2)
    if l1 < 1.0e-20 or l2 < 1.0e-20 or el < 1.0e-10:
        return 0.0, wp.vec3(0.0)
    n1h = n1 / wp.sqrt(l1)
    n2h = n2 / wp.sqrt(l2)
    th = wp.atan2(wp.dot(wp.cross(n1h, n2h), e / el), wp.dot(n1h, n2h))
    a = n1 / l1
    b = n2 / l2
    g = wp.vec3(0.0)
    if loc == 0:
        g = el * a
    elif loc == 1:
        g = el * b
    elif loc == 2:
        g = wp.dot(x0 - x3, e) / el * a + wp.dot(x1 - x3, e) / el * b
    else:
        g = -wp.dot(x0 - x2, e) / el * a - wp.dot(x1 - x2, e) / el * b
    return th, -g


@wp.func
def wrap_angle(a: float):
    pi = 3.14159265358979
    r = a
    if r > pi:
        r = r - 2.0 * pi
    if r < -pi:
        r = r + 2.0 * pi
    return r


@wp.func
def vertex_elastic(
    i: int, x: wp.array(dtype=wp.vec3),
    faces: wp.array(dtype=wp.vec3i), face_fabric: wp.array(dtype=wp.int32),
    dminv: wp.array(dtype=wp.mat22), area0: wp.array(dtype=float),
    face_ch: wp.array(dtype=wp.vec2i), face_sign: wp.array(dtype=wp.vec2),
    fabric_k: wp.array(dtype=wp.vec4), fabric_scale: wp.array(dtype=float),
    hinges: wp.array(dtype=wp.vec4i), hinge_k: wp.array(dtype=float), hinge_rest: wp.array(dtype=float),
    stitches: wp.array(dtype=wp.vec4i), stitch_w: wp.array(dtype=wp.vec3), stitch_k: wp.array(dtype=float),
    vf_ptr: wp.array(dtype=wp.int32), vf_face: wp.array(dtype=wp.int32), vf_loc: wp.array(dtype=wp.int32),
    vh_ptr: wp.array(dtype=wp.int32), vh_hinge: wp.array(dtype=wp.int32), vh_loc: wp.array(dtype=wp.int32),
    vs_ptr: wp.array(dtype=wp.int32), vs_stitch: wp.array(dtype=wp.int32), vs_loc: wp.array(dtype=wp.int32),
    gas_on: int,
):
    """Elastic force/Hessian (membrane, hinges, stitches) on vertex i, plus dV/dx_i for up to two
    chambers. Returns (f, H, ga, gb, ca, cb)."""
    fel = wp.vec3(0.0)
    Hel = wp.mat33(0.0)
    ga = wp.vec3(0.0)
    gb = wp.vec3(0.0)
    ca = int(-1)
    cb = int(-1)

    # --- membrane + gas (per incident face)
    for e in range(vf_ptr[i], vf_ptr[i + 1]):
        fi = vf_face[e]
        loc = vf_loc[e]
        t = faces[fi]
        xa = x[t[0]]
        xb = x[t[1]]
        xc = x[t[2]]
        D = dminv[fi]
        e1 = xb - xa
        e2 = xc - xa
        F1 = e1 * D[0, 0] + e2 * D[1, 0]
        F2 = e1 * D[0, 1] + e2 * D[1, 1]
        c0 = float(0.0)
        c1 = float(0.0)
        if loc == 0:
            c0 = -(D[0, 0] + D[1, 0])
            c1 = -(D[0, 1] + D[1, 1])
        elif loc == 1:
            c0 = D[0, 0]
            c1 = D[0, 1]
        else:
            c0 = D[1, 0]
            c1 = D[1, 1]
        E11 = 0.5 * (wp.dot(F1, F1) - 1.0)
        E22 = 0.5 * (wp.dot(F2, F2) - 1.0)
        E12 = 0.5 * wp.dot(F1, F2)
        fab = face_fabric[fi]
        k = fabric_k[fab]
        sc = fabric_scale[fab]
        kw = k[0] * sc
        kf = k[1] * sc
        ks = k[2] * sc
        if E11 < 0.0:
            kw = kw * k[3]
        if E22 < 0.0:
            kf = kf * k[3]
        A0 = area0[fi]
        d11 = F1 * c0
        d22 = F2 * c1
        d12 = 0.5 * (F2 * c0 + F1 * c1)
        fel = fel - A0 * (kw * E11 * d11 + kf * E22 * d22 + 4.0 * ks * E12 * d12)
        Hel = Hel + A0 * (kw * wp.outer(d11, d11) + kf * wp.outer(d22, d22) + 4.0 * ks * wp.outer(d12, d12)
                          + wp.identity(3, dtype=float) * (kw * wp.abs(E11) * c0 * c0 + kf * wp.abs(E22) * c1 * c1
                                                           + 4.0 * ks * wp.abs(E12 * c0 * c1)))
        if gas_on != 0:
            ch = face_ch[fi]
            if ch[0] >= 0:
                gv = wp.vec3(0.0)
                if loc == 0:
                    gv = wp.cross(xb, xc) / 6.0
                elif loc == 1:
                    gv = wp.cross(xc, xa) / 6.0
                else:
                    gv = wp.cross(xa, xb) / 6.0
                sg = face_sign[fi]
                for sl in range(2):
                    c = ch[sl]
                    if c >= 0:
                        if ca < 0 or ca == c:
                            ca = c
                            ga = ga + sg[sl] * gv
                        elif cb < 0 or cb == c:
                            cb = c
                            gb = gb + sg[sl] * gv

    # --- bending hinges
    for e in range(vh_ptr[i], vh_ptr[i + 1]):
        hi = vh_hinge[e]
        loc = vh_loc[e]
        hv = hinges[hi]
        th, g = hinge_grad(x[hv[0]], x[hv[1]], x[hv[2]], x[hv[3]], loc)
        kh = hinge_k[hi]
        dth = wrap_angle(th - hinge_rest[hi])
        fel = fel - kh * dth * g
        Hel = Hel + kh * wp.outer(g, g)

    # --- stitches: x_i tied to the point w0 x_a + w1 x_b + w2 x_c (point on triangle / edge)
    for e in range(vs_ptr[i], vs_ptr[i + 1]):
        si = vs_stitch[e]
        loc = vs_loc[e]
        st = stitches[si]
        sw = stitch_w[si]
        ds = x[st[0]] - (sw[0] * x[st[1]] + sw[1] * x[st[2]] + sw[2] * x[st[3]])
        w = float(1.0)
        if loc == 1:
            w = -sw[0]
        elif loc == 2:
            w = -sw[1]
        elif loc == 3:
            w = -sw[2]
        kst = stitch_k[si]
        fel = fel - kst * w * ds
        Hel = Hel + wp.identity(3, dtype=float) * (kst * w * w)

    return fel, Hel, ga, gb, ca, cb


@wp.kernel
def vbd_color(
    verts: wp.array(dtype=wp.int32),
    x: wp.array(dtype=wp.vec3), x_prev: wp.array(dtype=wp.vec3), y: wp.array(dtype=wp.vec3),
    mass: wp.array(dtype=float), pinned: wp.array(dtype=wp.int32),
    faces: wp.array(dtype=wp.vec3i), face_fabric: wp.array(dtype=wp.int32),
    dminv: wp.array(dtype=wp.mat22), area0: wp.array(dtype=float),
    face_ch: wp.array(dtype=wp.vec2i), face_sign: wp.array(dtype=wp.vec2),
    fabric_k: wp.array(dtype=wp.vec4), fabric_scale: wp.array(dtype=float),
    hinges: wp.array(dtype=wp.vec4i), hinge_k: wp.array(dtype=float), hinge_rest: wp.array(dtype=float),
    stitches: wp.array(dtype=wp.vec4i), stitch_w: wp.array(dtype=wp.vec3), stitch_k: wp.array(dtype=float),
    vf_ptr: wp.array(dtype=wp.int32), vf_face: wp.array(dtype=wp.int32), vf_loc: wp.array(dtype=wp.int32),
    vh_ptr: wp.array(dtype=wp.int32), vh_hinge: wp.array(dtype=wp.int32), vh_loc: wp.array(dtype=wp.int32),
    vs_ptr: wp.array(dtype=wp.int32), vs_stitch: wp.array(dtype=wp.int32), vs_loc: wp.array(dtype=wp.int32),
    p_gauge: wp.array(dtype=float), dp: wp.array(dtype=float), ch_area: wp.array(dtype=float), gas_alpha: float,
    inv_h2: float, beta_over_h: float, ground: int, ground_y: float, contact_k: float, friction: float,
    max_step: float, h: float, gas_on: int,
    dx_out: wp.array(dtype=float),
):
    tid = wp.tid()
    i = verts[tid]
    if pinned[i] != 0:
        dx_out[i] = 0.0
        return
    xi = x[i]
    m = mass[i]
    f = -m * inv_h2 * (xi - y[i])
    H = wp.identity(3, dtype=float) * (m * inv_h2)
    fel, Hel, ga, gb, ca, cb = vertex_elastic(
        i, x, faces, face_fabric, dminv, area0, face_ch, face_sign, fabric_k, fabric_scale,
        hinges, hinge_k, hinge_rest, stitches, stitch_w, stitch_k,
        vf_ptr, vf_face, vf_loc, vh_ptr, vh_hinge, vh_loc, vs_ptr, vs_stitch, vs_loc, gas_on)

    # --- gas pressure (isothermal): force p_gauge * dV/dx.
    # Exact diagonal Hessian block is (p/V) g g^T, but the pressure is refreshed only once per
    # iteration (Jacobi), which is unstable when the gas is stiffer than the fabric (sealed chambers,
    # soft films). "Coherent mode" correction: if every vertex moves along its normal, the pressure
    # change felt here is (p/V) * S_c * |g| per unit displacement (S_c = chamber area ~ sum_j |g_j|).
    # gas_alpha in [0,1] blends it in (0.5 = always stable, slower volume-preserving modes at 1).
    if ca >= 0:
        f = f + p_gauge[ca] * ga
        lg = wp.length(ga)
        H = H + dp[ca] * (1.0 + gas_alpha * ch_area[ca] / wp.max(lg, 1.0e-12)) * wp.outer(ga, ga)
    if cb >= 0:
        f = f + p_gauge[cb] * gb
        lg2 = wp.length(gb)
        H = H + dp[cb] * (1.0 + gas_alpha * ch_area[cb] / wp.max(lg2, 1.0e-12)) * wp.outer(gb, gb)

    # --- Rayleigh damping on the elastic part
    u = xi - x_prev[i]
    f = f + fel - beta_over_h * (Hel * u)
    H = H + (1.0 + beta_over_h) * Hel

    # --- ground plane (penalty + lagged Coulomb friction), solver Y-up
    if ground != 0:
        pen = ground_y - xi[1]
        if pen > 0.0:
            lam = contact_k * pen
            f = f + wp.vec3(0.0, lam, 0.0)
            H = H + wp.mat33(0.0, 0.0, 0.0, 0.0, contact_k, 0.0, 0.0, 0.0, 0.0)
            ut = wp.vec3(u[0], 0.0, u[2])
            un = wp.length(ut)
            eps = 1.0e-4 * h
            coef = friction * lam / wp.max(un, eps)
            f = f - coef * ut
            H = H + wp.mat33(coef, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, coef)

    det = wp.determinant(H)
    dx = wp.vec3(0.0)
    if wp.abs(det) > 1.0e-30:
        dx = wp.inverse(H) * f
    n = wp.length(dx)
    if n > max_step:
        dx = dx * (max_step / n)
    x[i] = xi + dx
    dx_out[i] = n


@wp.kernel
def elastic_forces(
    x: wp.array(dtype=wp.vec3),
    faces: wp.array(dtype=wp.vec3i), face_fabric: wp.array(dtype=wp.int32),
    dminv: wp.array(dtype=wp.mat22), area0: wp.array(dtype=float),
    face_ch: wp.array(dtype=wp.vec2i), face_sign: wp.array(dtype=wp.vec2),
    fabric_k: wp.array(dtype=wp.vec4), fabric_scale: wp.array(dtype=float),
    hinges: wp.array(dtype=wp.vec4i), hinge_k: wp.array(dtype=float), hinge_rest: wp.array(dtype=float),
    stitches: wp.array(dtype=wp.vec4i), stitch_w: wp.array(dtype=wp.vec3), stitch_k: wp.array(dtype=float),
    vf_ptr: wp.array(dtype=wp.int32), vf_face: wp.array(dtype=wp.int32), vf_loc: wp.array(dtype=wp.int32),
    vh_ptr: wp.array(dtype=wp.int32), vh_hinge: wp.array(dtype=wp.int32), vh_loc: wp.array(dtype=wp.int32),
    vs_ptr: wp.array(dtype=wp.int32), vs_stitch: wp.array(dtype=wp.int32), vs_loc: wp.array(dtype=wp.int32),
    f_out: wp.array(dtype=wp.vec3), H_out: wp.array(dtype=wp.mat33), gV_out: wp.array(dtype=wp.vec3),
):
    """Diagnostics/tests only: elastic force, Hessian block and dV/dx (first chamber) per vertex."""
    i = wp.tid()
    fel, Hel, ga, gb, ca, cb = vertex_elastic(
        i, x, faces, face_fabric, dminv, area0, face_ch, face_sign, fabric_k, fabric_scale,
        hinges, hinge_k, hinge_rest, stitches, stitch_w, stitch_k,
        vf_ptr, vf_face, vf_loc, vh_ptr, vh_hinge, vh_loc, vs_ptr, vs_stitch, vs_loc, 1)
    f_out[i] = fel
    H_out[i] = Hel
    gV_out[i] = ga


@wp.kernel
def face_stress(x: wp.array(dtype=wp.vec3), faces: wp.array(dtype=wp.vec3i), face_fabric: wp.array(dtype=wp.int32),
                dminv: wp.array(dtype=wp.mat22), fabric_k: wp.array(dtype=wp.vec4),
                fabric_scale: wp.array(dtype=float),
                strain: wp.array(dtype=float), tension: wp.array(dtype=wp.vec2),
                tension_warp_weft: wp.array(dtype=wp.vec2)):
    fi = wp.tid()
    t = faces[fi]
    D = dminv[fi]
    e1 = x[t[1]] - x[t[0]]
    e2 = x[t[2]] - x[t[0]]
    F1 = e1 * D[0, 0] + e2 * D[1, 0]
    F2 = e1 * D[0, 1] + e2 * D[1, 1]
    E11 = 0.5 * (wp.dot(F1, F1) - 1.0)
    E22 = 0.5 * (wp.dot(F2, F2) - 1.0)
    E12 = 0.5 * wp.dot(F1, F2)
    fab = face_fabric[fi]
    k = fabric_k[fab]
    sc = fabric_scale[fab]
    kw = k[0] * sc
    kf = k[1] * sc
    if E11 < 0.0:
        kw = kw * k[3]
    if E22 < 0.0:
        kf = kf * k[3]
    S11 = kw * E11
    S22 = kf * E22
    S12 = 2.0 * k[2] * sc * E12
    # principal Green strain -> max principal stretch
    me = 0.5 * (E11 + E22)
    re = wp.sqrt(0.25 * (E11 - E22) * (E11 - E22) + E12 * E12)
    strain[fi] = wp.sqrt(wp.max(1.0 + 2.0 * (me + re), 0.0))
    ms = 0.5 * (S11 + S22)
    rs = wp.sqrt(0.25 * (S11 - S22) * (S11 - S22) + S12 * S12)
    tension[fi] = wp.vec2(ms + rs, ms - rs)
    tension_warp_weft[fi] = wp.vec2(S11, S22)
