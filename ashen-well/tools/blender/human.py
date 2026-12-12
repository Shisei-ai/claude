"""MakeHuman の素体（CC0）を読み、体つきの差分を混ぜ、Blender の物にする。
座標：素体は Y が上・単位 0.1m・正面 +Z。Blender では Z が上・m・正面 -Y に直す。"""
import os, math, numpy as np, bpy, bmesh
from mathutils import Vector

# 体つき：男性・二十代半ば。東アジアと欧州の中間、引き締まった筋肉、やや高め、等身はやや理想寄り
MIX = {'asian-male-young': .55, 'caucasian-male-young': .45,
       'universal-male-young-maxmuscle-averageweight': .42,
       'universal-male-young-averagemuscle-minweight': .25,
       'male-young-averagemuscle-averageweight-maxheight': .16,
       'male-young-averagemuscle-averageweight-idealproportions': .7}


def to_bl(a):
    a = np.asarray(a, dtype=np.float64)
    return np.stack([a[..., 0], -a[..., 2], a[..., 1]], -1) * 0.1


def load(cache, mix=MIX):
    V, VT, F, G = [], [], [], []   # F: [(v idx...), (vt idx...)], G: group per face
    g = None
    for line in open(os.path.join(cache, 'base.obj')):
        if line.startswith('v '):
            V.append([float(x) for x in line.split()[1:4]])
        elif line.startswith('vt '):
            VT.append([float(x) for x in line.split()[1:3]])
        elif line.startswith('g '):
            g = line.split()[1]
        elif line.startswith('f '):
            vs, ts = [], []
            for c in line.split()[1:]:
                p = c.split('/')
                vs.append(int(p[0]) - 1)
                ts.append(int(p[1]) - 1 if len(p) > 1 and p[1] else -1)
            F.append((vs, ts))
            G.append(g)
    V = np.array(V)
    for name, w in mix.items():
        for line in open(os.path.join(cache, name + '.target')):
            if line[:1].isdigit():
                p = line.split()
                V[int(p[0])] += w * np.array([float(p[1]), float(p[2]), float(p[3])])
    V = to_bl(V)
    H = {'V': V, 'VT': np.array(VT), 'F': F, 'G': G}
    # 関節：joint-* の小さな箱の中心
    J = {}
    for (vs, _), gg in zip(F, G):
        if gg and gg.startswith('joint-'):
            J.setdefault(gg[6:], set()).update(vs)
    H['J'] = {k: Vector(V[list(s)].mean(0)) for k, s in J.items()}
    # 足の裏を床（z=0）に：体の頂点の最低点
    body = set()
    for (vs, _), gg in zip(F, G):
        if gg == 'body':
            body.update(vs)
    zmin = V[list(body), 2].min()
    V[:, 2] -= zmin
    for k in H['J']:
        H['J'][k].z -= zmin
    return H


def make(H, name, groups, face_ok=None, uv=True):
    """指定した群の面だけで物を作る。face_ok(面の中心 Vector) で更に選べる"""
    V, F, G, VT = H['V'], H['F'], H['G'], H['VT']
    sel = [i for i, g in enumerate(G) if g in groups]
    if face_ok:
        sel = [i for i in sel if face_ok(Vector(V[F[i][0]].mean(0)))]
    used = sorted({v for i in sel for v in F[i][0]})
    remap = {v: k for k, v in enumerate(used)}
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bv = [bm.verts.new(V[v]) for v in used]
    bm.verts.index_update()
    uvl = bm.loops.layers.uv.new('UVMap') if uv else None
    for i in sel:
        vs, ts = F[i]
        try:
            f = bm.faces.new([bv[remap[v]] for v in vs])
        except ValueError:
            continue
        if uv:
            for lo, t in zip(f.loops, ts):
                if t >= 0:
                    lo[uvl].uv = VT[t]
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    ob['mh_index'] = used  # 素体の頂点番号（重み写しなどに使う）
    return ob


# ---------------- 骨 ----------------
FING = {1: 'thumb', 2: 'index', 3: 'middle', 4: 'ring', 5: 'pinky'}


def bones(J):
    """関節から骨を作る。名前 -> (頭, 尾, 親, 変形するか)。左右は .L/.R（+X が体の左）"""
    V = lambda v: Vector(v)
    B = {'root': (V((0, 0, 0)), V((0, .25, 0)), None, False),
         'hips': (J['pelvis'], J['spine-3'], 'root', True),
         'spine': (J['spine-3'], J['spine-1'], 'hips', True),
         'chest': (J['spine-1'], J['neck'], 'spine', True),
         'neck': (J['neck'], J['head'], 'chest', True),
         'head': (J['head'], J['head-2'], 'neck', True)}
    for s, L in (('l', 'L'), ('r', 'R')):
        j = lambda k: J[s + '-' + k]
        B['shoulder.' + L] = (j('clavicle'), j('shoulder'), 'chest', True)
        B['upper_arm.' + L] = (j('shoulder'), j('elbow'), 'shoulder.' + L, True)
        B['forearm.' + L] = (j('elbow'), j('hand'), 'upper_arm.' + L, True)
        B['hand.' + L] = (j('hand'), j('finger-3-2'), 'forearm.' + L, True)
        for n, nm in FING.items():
            ks = [1, 2, 3, 4] if n == 1 else [2, 3, 4]
            pts = [j(f'finger-{n}-{k}') for k in ks]
            pts.append(pts[-1] + (pts[-1] - pts[-2]) * .85)
            for i in range(len(pts) - 1):
                B[f'{nm}.{i + 1:02d}.{L}'] = (pts[i], pts[i + 1], 'hand.' + L if i == 0 else f'{nm}.{i:02d}.{L}', True)
        B['thigh.' + L] = (j('upper-leg'), j('knee'), 'hips', True)
        B['shin.' + L] = (j('knee'), j('ankle'), 'thigh.' + L, True)
        B['foot.' + L] = (j('ankle'), j('foot-1'), 'shin.' + L, True)
        B['toe.' + L] = (j('foot-1'), j('foot-2'), 'foot.' + L, True)
    return B


def armature(name, B, rolls=None):
    ad = bpy.data.armatures.new(name)
    ob = bpy.data.objects.new(name, ad)
    bpy.context.scene.collection.objects.link(ob)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.mode_set(mode='EDIT')
    eb = {}
    for k, (h, t, p, d) in B.items():
        b = ad.edit_bones.new(k)
        b.head, b.tail, b.use_deform = h, t, d
        eb[k] = b
    for k, (h, t, p, d) in B.items():
        if p:
            eb[k].parent = eb[p]
        # 腕と脚は前（-Y）、指は手の甲の側を z に揃える。ひねりの基準が左右でそろう
        if rolls and k in rolls:
            eb[k].align_roll(rolls[k])
        else:
            eb[k].align_roll(Vector((0, -1, 0)) if abs(eb[k].vector.normalized().y) < .9 else Vector((0, 0, 1)))
    bpy.ops.object.mode_set(mode='OBJECT')
    for pb in ob.pose.bones:
        pb.rotation_mode = 'QUATERNION'
    return ob


def auto_weights(mesh, arm):
    bpy.ops.object.select_all(action='DESELECT')
    mesh.select_set(True)
    arm.select_set(True)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.parent_set(type='ARMATURE_AUTO')


def copy_weights(src, dst, only=None):
    """dst の各頂点へ、src のいちばん近い頂点の重みを写す"""
    from mathutils import kdtree
    kd = kdtree.KDTree(len(src.data.vertices))
    for v in src.data.vertices:
        kd.insert(v.co, v.index)
    kd.balance()
    names = {g.index: g.name for g in src.vertex_groups}
    for v in dst.data.vertices:
        _, i, _ = kd.find(v.co)
        for g in src.data.vertices[i].groups:
            n = names[g.group]
            if only and n not in only:
                continue
            vg = dst.vertex_groups.get(n) or dst.vertex_groups.new(name=n)
            vg.add([v.index], g.weight, 'REPLACE')


def repose(H, arm_down=24, elbow=8):
    """素体の腕を下ろした姿を、新しい基準の形にする（外套を肩から自然に垂らすため）"""
    from mathutils import Quaternion
    B = bones(H['J'])
    arm = armature('tmp_rig', B)
    body = make(H, 'tmp_body', {'body'}, uv=False)
    auto_weights(body, arm)
    allg = set(g for g in H['G'] if g)
    full = make(H, 'tmp_full', allg, uv=False)
    idx = full['mh_index']
    copy_weights(body, full)
    full.parent = arm
    m = full.modifiers.new('arm', 'ARMATURE')
    m.object = arm
    for s, L in ((1, 'L'), (-1, 'R')):
        pb = arm.pose.bones['upper_arm.' + L]
        rest = arm.data.bones['upper_arm.' + L].matrix_local.to_quaternion()
        ad = arm_down[0 if L == 'L' else 1] if isinstance(arm_down, (tuple, list)) else arm_down    # (左, 右) で別々にも下ろせる
        el = elbow[0 if L == 'L' else 1] if isinstance(elbow, (tuple, list)) else elbow
        qa = Quaternion((0, 1, 0), math.radians(ad) * s)  # 体の左は +Y まわり、右は -Y まわりで下がる
        pb.rotation_quaternion = rest.inverted() @ qa @ rest
        pb2 = arm.pose.bones['forearm.' + L]
        rest2 = arm.data.bones['forearm.' + L].matrix_local.to_quaternion()
        pb2.rotation_quaternion = rest2.inverted() @ Quaternion((1, 0, 0), math.radians(-el)) @ rest2
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    me = full.evaluated_get(dg).to_mesh()
    V = H['V']
    for k, v in enumerate(me.vertices):
        V[idx[k]] = v.co
    full.evaluated_get(dg).to_mesh_clear()
    for o in (full, body, arm):
        bpy.data.objects.remove(o, do_unlink=True)
    # 関節の位置を、動いた箱から取り直す
    Jn = {}
    for (vs, _), gg in zip(H['F'], H['G']):
        if gg and gg.startswith('joint-'):
            Jn.setdefault(gg[6:], set()).update(vs)
    H['J'] = {k: Vector(V[list(s)].mean(0)) for k, s in Jn.items()}
    return H
