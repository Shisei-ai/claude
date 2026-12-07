"""灰の井戸：人型の共通部品（Blender 5 / bpy をヘッドレスで使う）

座標：Blender の Z が上、キャラクターは -Y を向く。+X がキャラクターの左。
glTF に書き出すと、ゲームでは +Z を向き、+X が左になる（ゲームの向きと同じ）。

ここにあるもの
- 色：sRGB の 16 進数を、頂点色用の線形値にする
- 体：スキンモディファイアで、つなぎ目のない低ポリの体を作る
- 骨：人型の骨組み（名前はゲーム側と共通）
- 動き：骨ごとの回転を「アーマチュア空間の XYZ オイラー角（度）」で書き、キーを打つ
"""
import bpy, bmesh, math, random
from mathutils import Vector, Euler, Quaternion, Matrix

D = math.radians


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.fps = 30
    return sc


def lin(h, a=1.0):
    def f(c):
        c /= 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    return (f((h >> 16) & 255), f((h >> 8) & 255), f(h & 255), a)


def link(ob):
    bpy.context.scene.collection.objects.link(ob)
    return ob


def bake(ob):
    """モディファイアを焼き込み、ただのメッシュにする"""
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    ob.modifiers.clear()
    old = ob.data
    ob.data = me
    bpy.data.meshes.remove(old)
    return ob


# ---------------- 材質 ----------------
def mat_vcol(name, rough=0.9):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes.get('Principled BSDF')
    ca = nt.nodes.new('ShaderNodeVertexColor')
    ca.layer_name = 'Color'
    nt.links.new(ca.outputs['Color'], bsdf.inputs['Base Color'])
    bsdf.inputs['Roughness'].default_value = rough
    return m


def mat_glow(name, col=0xffb070, strength=6):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes.get('Principled BSDF')
    c = lin(col)
    bsdf.inputs['Base Color'].default_value = c
    bsdf.inputs['Emission Color'].default_value = c
    bsdf.inputs['Emission Strength'].default_value = strength
    return m


def paint(ob, fn):
    """面ごとに色を塗る。fn(面の中心 Vector, 面) -> (r,g,b,a) 線形"""
    me = ob.data
    ca = me.color_attributes.get('Color') or me.color_attributes.new('Color', 'FLOAT_COLOR', 'CORNER')
    for p in me.polygons:
        c = fn(p.center.copy(), p)
        for li in p.loop_indices:
            ca.data[li].color = c
    me.color_attributes.active_color = ca
    return ob


def flat(ob):
    for p in ob.data.polygons:
        p.use_smooth = False


def vary(c, k=0.08, rnd=random.Random(7)):
    f = 1 + (rnd.random() - 0.5) * 2 * k
    return (c[0] * f, c[1] * f, c[2] * f, c[3])


# ---------------- 体（スキンモディファイア） ----------------
def skin_body(name, joints, edges, radii, subdiv=1, root=0):
    me = bpy.data.meshes.new(name)
    me.from_pydata([Vector(j) for j in joints], edges, [])
    ob = link(bpy.data.objects.new(name, me))
    sk = ob.modifiers.new('skin', 'SKIN')
    sk.branch_smoothing = 0.3
    for i, v in enumerate(me.skin_vertices[0].data):
        r = radii[i]
        v.radius = r if isinstance(r, (tuple, list)) else (r, r)
        v.use_root = (i == root)
    if subdiv:
        ob.modifiers.new('sub', 'SUBSURF').levels = subdiv
    bake(ob)
    flat(ob)
    return ob


def prim(kind, name, loc=(0, 0, 0), rot=(0, 0, 0), scale=(1, 1, 1), **kw):
    bm = bmesh.new()
    if kind == 'sphere':
        bmesh.ops.create_uvsphere(bm, u_segments=kw.get('seg', 10), v_segments=kw.get('ring', 6), radius=kw.get('r', 0.5))
    elif kind == 'ico':
        bmesh.ops.create_icosphere(bm, subdivisions=kw.get('sub', 1), radius=kw.get('r', 0.5))
    elif kind == 'cyl':
        bmesh.ops.create_cone(bm, cap_ends=kw.get('caps', True), segments=kw.get('seg', 8), radius1=kw.get('r1', 0.5), radius2=kw.get('r2', kw.get('r1', 0.5)), depth=kw.get('h', 1))
    elif kind == 'box':
        bmesh.ops.create_cube(bm, size=1)
    elif kind == 'torus':
        R, r, s1, s2 = kw.get('R', 0.5), kw.get('r', 0.1), kw.get('seg', 12), kw.get('seg2', 5)
        vs = [[bm.verts.new(((R + r * math.cos(b)) * math.cos(a), (R + r * math.cos(b)) * math.sin(a), r * math.sin(b)))
               for b in [j / s2 * math.tau for j in range(s2)]] for a in [i / s1 * math.tau for i in range(s1)]]
        for i in range(s1):
            for j in range(s2):
                bm.faces.new((vs[i][j], vs[(i + 1) % s1][j], vs[(i + 1) % s1][(j + 1) % s2], vs[i][(j + 1) % s2]))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = link(bpy.data.objects.new(name, me))
    ob.location, ob.rotation_euler, ob.scale = loc, Euler([D(a) for a in rot]), scale
    apply_tf(ob)
    flat(ob)
    return ob


def apply_tf(ob):
    bpy.context.view_layer.update()  # 位置・回転・大きさを matrix_world に反映させてから読む
    mw = ob.matrix_world.copy()
    ob.data.transform(mw)
    ob.matrix_world = Matrix.Identity(4)


def ring_sheet(name, rows, seg, gap_fn, jag=0.0, seed=3):
    """外套のような、前が割れた筒。rows=[(z, 半径x, 半径y, y ずれ)]、gap_fn(行番号)->前の割れ目の角度（度）"""
    rnd = random.Random(seed)
    bm = bmesh.new()
    grid = []
    for ri, (z, rx, ry, oy) in enumerate(rows):
        g = D(gap_fn(ri))
        row = []
        for i in range(seg + 1):
            a = g / 2 + (math.tau - g) * i / seg  # a=0 が前（-Y）
            zz = z
            if ri == len(rows) - 1 and jag:
                zz += (jag if i % 2 else -jag * 0.4) * (0.6 + rnd.random() * 0.8)
            row.append(bm.verts.new((math.sin(a) * rx, -math.cos(a) * ry + oy, zz)))
        grid.append(row)
    for r in range(len(grid) - 1):
        for i in range(seg):
            bm.faces.new((grid[r][i], grid[r][i + 1], grid[r + 1][i + 1], grid[r + 1][i]))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = link(bpy.data.objects.new(name, me))
    flat(ob)
    return ob


def solidify(ob, t):
    m = ob.modifiers.new('sol', 'SOLIDIFY')
    m.thickness = t
    m.offset = 0
    bake(ob)
    flat(ob)
    return ob


def set_mat(ob, mat):
    ob.data.materials.clear()
    ob.data.materials.append(mat)


# ---------------- 骨 ----------------
# 人型の骨（頭、尾、親、変形するか）
def humanoid_bones(s=1.0):
    B = {
        'root': ((0, 0, 0), (0, 0, 0.25), None, False),
        'hips': ((0, 0, 0.95), (0, 0, 1.08), 'root', True),
        'spine': ((0, 0, 1.08), (0, 0, 1.28), 'hips', True),
        'chest': ((0, 0, 1.28), (0, 0, 1.46), 'spine', True),
        'neck': ((0, 0, 1.46), (0, 0, 1.56), 'chest', True),
        'head': ((0, 0, 1.56), (0, 0, 1.80), 'neck', True),
        'upper_arm.L': ((0.18, 0, 1.44), (0.33, 0, 1.20), 'chest', True),
        'forearm.L': ((0.33, 0, 1.20), (0.45, -0.02, 0.99), 'upper_arm.L', True),
        'hand.L': ((0.45, -0.02, 0.99), (0.50, -0.03, 0.89), 'forearm.L', True),
        'thigh.L': ((0.10, 0, 0.92), (0.11, -0.01, 0.50), 'hips', True),
        'shin.L': ((0.11, -0.01, 0.50), (0.12, 0.01, 0.10), 'thigh.L', True),
        'foot.L': ((0.12, 0.01, 0.10), (0.12, -0.13, 0.03), 'shin.L', True),
        # 持ち手：武器の刃先が骨の向き（+Y）になる
        'grip.L': ((0.475, -0.03, 0.935), (0.475, -0.23, 0.935), 'hand.L', False),
        # 盾をつける腕の外側
        'shield.L': ((0.40, 0.0, 1.10), (0.48, 0.0, 1.10), 'forearm.L', False),
    }
    out = {}
    for k, (h, t, p, d) in B.items():
        out[k] = (Vector(h) * s, Vector(t) * s, p, d)
        if k.endswith('.L'):
            m = k[:-2] + '.R'
            out[m] = (Vector((-h[0], h[1], h[2])) * s, Vector((-t[0], t[1], t[2])) * s, (p[:-2] + '.R') if p and p.endswith('.L') else p, d)
    return out


def make_armature(name, bones, extra=None):
    ad = bpy.data.armatures.new(name)
    ob = link(bpy.data.objects.new(name, ad))
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.mode_set(mode='EDIT')
    eb = {}
    allb = dict(bones)
    if extra:
        allb.update(extra)
    for k, (h, t, p, d) in allb.items():
        b = ad.edit_bones.new(k)
        b.head, b.tail = h, t
        b.use_deform = d
        b.roll = 0
        eb[k] = b
    for k, (h, t, p, d) in allb.items():
        if p:
            eb[k].parent = eb[p]
            eb[k].use_connect = False
    bpy.ops.object.mode_set(mode='OBJECT')
    for pb in ob.pose.bones:
        pb.rotation_mode = 'QUATERNION'
    return ob


def weight_auto(body, arm):
    bpy.ops.object.select_all(action='DESELECT')
    body.select_set(True)
    arm.select_set(True)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.parent_set(type='ARMATURE_AUTO')


def weight_fn(ob, fn):
    """fn(頂点の位置) -> {骨名: 重み}"""
    for v in ob.data.vertices:
        for b, w in fn(v.co.copy()).items():
            vg = ob.vertex_groups.get(b) or ob.vertex_groups.new(name=b)
            vg.add([v.index], w, 'REPLACE')


def rigid(ob, bone):
    return weight_fn(ob, lambda co: {bone: 1.0})


def join(objs, into):
    bpy.ops.object.select_all(action='DESELECT')
    for o in objs:
        o.select_set(True)
    into.select_set(True)
    bpy.context.view_layer.objects.active = into
    bpy.ops.object.join()
    return into


def bind(ob, arm):
    ob.parent = arm
    m = ob.modifiers.get('Armature') or ob.modifiers.new('Armature', 'ARMATURE')
    m.object = arm


# ---------------- 動き ----------------
def rest_q(arm):
    return {b.name: b.matrix_local.to_quaternion() for b in arm.data.bones}


def mirror_pose(p):
    out = {}
    for k, v in p.items():
        mk = k[:-2] + ('.R' if k.endswith('.L') else '.L') if k[-2:] in ('.L', '.R') else k
        if k == 'loc':
            out[k] = (-v[0], v[1], v[2])
        else:
            out[mk] = (v[0], -v[1], -v[2])
    return out


def add_pose(*ps):
    out = {}
    for p in ps:
        for k, v in p.items():
            o = out.get(k, (0, 0, 0))
            out[k] = (o[0] + v[0], o[1] + v[1], o[2] + v[2])
    return out


def clip(arm, name, keys, fps=30):
    """keys=[(秒, {骨: (rx,ry,rz) 度, 'loc': (x,y,z) 腰の移動 m})]。書かない骨は休みの姿勢"""
    R = rest_q(arm)
    act = bpy.data.actions.new(name)
    act.use_fake_user = True
    arm.animation_data_create()
    arm.animation_data.action = act
    for t, pose in keys:
        f = round(t * fps)
        for pb in arm.pose.bones:
            e = pose.get(pb.name, (0, 0, 0))
            qa = Euler((D(e[0]), D(e[1]), D(e[2])), 'XYZ').to_quaternion()
            r = R[pb.name]
            pb.rotation_quaternion = r.inverted() @ qa @ r
            pb.keyframe_insert('rotation_quaternion', frame=f)
            if pb.name == 'hips':
                l = pose.get('loc', (0, 0, 0))
                pb.location = r.inverted() @ Vector(l)
                pb.keyframe_insert('location', frame=f)
    return act
