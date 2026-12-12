"""骨組みと重み（どの骨に、どれだけついて動くか）。
- 体：MakeHuman の素体まるごとに自動の重み（熱の拡がりで決める）をつけ、それを「重みの元」にする
- 服：いちばん近い素体の頂点の重みを写す。ゆったりした服は、使ってよい骨を絞り、ならして（smooth）引きつれを防ぐ
- 外套：裾に「鎖の骨」を入れる（ゲームの中で、ばねのように揺らす）
- 受け口：剣の握り（握りこぶしの中、刃は人差し指の側へ）・盾（前腕の外側）・灯（左の腰）"""
import bpy, math
from mathutils import Vector, Matrix
import human


def hand_frame(J, s):
    """手の形から、握りの位置・刃の向き・手のひらの向きを決める（s は 'l' か 'r'）"""
    j = lambda k: Vector(J[f'{s}-{k}'])
    wrist = j('hand')
    k2, k5 = j('finger-2-2'), j('finger-5-2')          # 人差し指と小指の付け根の関節
    mid = j('finger-3-2')
    d_hand = (mid - wrist).normalized()
    axis = (k2 - k5).normalized()                        # 小指→人差し指：握った剣の刃の向き
    n = d_hand.cross(axis).normalized()                  # 手のひらの向き（親指のある側を正にそろえる）
    thumb = j('finger-1-4')
    palm_c = (wrist + mid) / 2
    if n.dot(thumb - palm_c) < 0:
        n = -n
    # 握りの中心＝握りこぶしの指の輪の中心（指を巻き込んだ形で測った値）。
    # 開いた手で決めると、握ったとき柄が指の輪の外に出て「持っていない」ように見える
    side = axis.cross(n)          # 刃にも手のひらにも直角（指先の側）
    grip = (k2 + k5) / 2 + n * .003 + d_hand * .012 + side * .0215 - axis * .0073
    return dict(wrist=wrist, axis=axis, n=n, grip=grip, d_hand=d_hand)


def bones(J):
    B = human.bones(J)
    rolls = {}
    for s, L in (('l', 'L'), ('r', 'R')):
        f = hand_frame(J, s)
        B[f'grip.{L}'] = (f['grip'], f['grip'] + f['axis'] * .1, f'hand.{L}', False)
        rolls[f'grip.{L}'] = f['n']
    # 灯：吊り帯の端（左の腰の前）
    lp = Vector(J['l-upper-leg']) + Vector((.1, -.1, 0))
    B['lamp'] = (lp, lp + Vector((0, 0, .1)), 'hips', False)
    return B, rolls


def sockets_extra(B, rolls):
    """受け口の向き（ゲームの座標：Y が上、Z が前の逆…ではなく glTF の座標）を書き残す。
    glTF は Blender の (x, y, z) を (x, z, -y) にする"""
    g = lambda v: [v.x, v.z, -v.y]
    ex = {}
    for k in ('grip.L', 'grip.R'):
        h, t, _, _ = B[k]
        ex[k] = {'fwd': g((t - h).normalized()), 'up': g(rolls[k].normalized())}
    return ex


def weight_source(H, arm):
    """素体まるごと（服の下も含む）に自動の重み。服の重みの元にする"""
    src = human.make(H, 'wsrc', {'body'}, uv=False)
    human.auto_weights(src, arm)
    return src


def copy(src, dst, allow=None, smooth=0, scale=None, fallback='chest', remap=None):
    """近い頂点の重みを写す。allow：使ってよい骨（ほかの骨の分は、残りに配り直す）。
    remap：骨の読み替え（例：足首の重みを脛へ）。allow で捨てる前に読み替える（床まで届く裾は足の骨の近くにあり、
    読み替えないと使える骨が一つも残らず、fallback の胸に付いて、体を前へ傾けると裾が後ろへ跳ね上がる）"""
    from mathutils import kdtree
    kd = kdtree.KDTree(len(src.data.vertices))
    for v in src.data.vertices:
        kd.insert(v.co, v.index)
    kd.balance()
    names = {g.index: g.name for g in src.vertex_groups}
    for g in list(dst.vertex_groups):
        dst.vertex_groups.remove(g)
    groups = {}
    for v in dst.data.vertices:
        ws = {}
        for co, i, d in kd.find_n(v.co, 3):    # 近い三つを距離で混ぜる（境目をなめらかに）
            k = 1 / (d + .004)
            for g in src.data.vertices[i].groups:
                nm = names[g.group]
                nm = remap.get(nm, nm) if remap else nm
                ws[nm] = ws.get(nm, 0) + g.weight * k
        raw = ws
        if allow:
            ws = {b: w for b, w in ws.items() if b in allow}
        allowed = ws
        if scale:
            ws = scale(v.co, ws)
        # 重みが空になった頂点は、体が動いても元の場所に取り残され、細長い棘になる。必ずどこかの骨につける
        if sum(ws.values()) <= 1e-6:
            ws = allowed
        if sum(ws.values()) <= 1e-6:
            ws = {fallback: 1.0} if fallback else raw
        tot = sum(ws.values())
        if tot <= 0:
            continue
        for b, w in ws.items():
            if w / tot < .01:
                continue
            vg = groups.get(b) or dst.vertex_groups.new(name=b)
            groups[b] = vg
            vg.add([v.index], w / tot, 'REPLACE')
    if smooth:
        smooth_weights(dst, smooth)


def rigid(ob, bone):
    for g in list(ob.vertex_groups):
        ob.vertex_groups.remove(g)
    vg = ob.vertex_groups.new(name=bone)
    vg.add([v.index for v in ob.data.vertices], 1.0, 'REPLACE')


def smooth_weights(ob, n=2, factor=.5):
    bpy.ops.object.select_all(action='DESELECT')
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.mode_set(mode='WEIGHT_PAINT')
    bpy.ops.object.vertex_group_smooth(group_select_mode='ALL', factor=factor, repeat=n)
    bpy.ops.object.mode_set(mode='OBJECT')


def finish(ob, limit=4):
    bpy.ops.object.select_all(action='DESELECT')
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.vertex_group_limit_total(group_select_mode='ALL', limit=limit)
    bpy.ops.object.vertex_group_normalize_all(group_select_mode='ALL', lock_active=False)


def cloak_chains(arm, cl, NR, NS, cols=(.06, .28, .5, .72, .94), rows=(.1, .38, .68, 1.0), parent='chest'):
    """外套（格子のまま）に鎖の骨を足し、格子の位置から重みをつける。行 r・列 i の頂点は r*NS+i 番"""
    vs = cl.data.vertices
    P = lambda t, u: vs[round(t * (NR - 1)) * NS + round(u * (NS - 1))].co.copy()
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode='EDIT')
    eb = arm.data.edit_bones
    names = []
    for c, u in enumerate(cols):
        prev = eb[parent]
        chain = []
        for k in range(len(rows) - 1):
            nm = f'cloak.{c}.{k}'
            b = eb.new(nm)
            b.head, b.tail = P(rows[k], u), P(rows[k + 1], u)
            b.parent = prev
            b.use_deform = True
            b.align_roll(Vector((0, -1, 0)))
            prev = b
            chain.append(nm)
        names.append(chain)
    bpy.ops.object.mode_set(mode='OBJECT')
    for pb in arm.pose.bones:
        pb.rotation_mode = 'QUATERNION'
    for g in list(cl.vertex_groups):
        cl.vertex_groups.remove(g)
    G = {}
    vg = lambda n: G.get(n) or G.setdefault(n, cl.vertex_groups.new(name=n))
    nb = len(rows) - 1
    for r in range(NR):
        t = r / (NR - 1)
        # 鎖に沿った位置 s：骨 k の中ほどが k+0.5。いちばん上は胸の骨
        if t <= rows[0]:
            s = -.5
        else:
            k = max(i for i in range(nb) if rows[i] <= t) if t < rows[-1] else nb - 1
            s = k + (t - rows[k]) / (rows[k + 1] - rows[k])
        s = min(max(s, -.5), nb - .5)
        rw = {}
        for k in range(-1, nb):
            w = max(0, 1 - abs(s - (k + .5)))
            if w > 0:
                rw[k] = w
        for i in range(NS):
            u = i / (NS - 1)
            # 列：となりの二本の鎖を混ぜる
            if u <= cols[0]:
                cw = {0: 1}
            elif u >= cols[-1]:
                cw = {len(cols) - 1: 1}
            else:
                c = max(j for j in range(len(cols)) if cols[j] <= u)
                f = (u - cols[c]) / (cols[c + 1] - cols[c])
                cw = {c: 1 - f, c + 1: f}
            idx = r * NS + i
            for k, w1 in rw.items():
                if k < 0:
                    vg(parent).add([idx], w1, 'ADD')
                    continue
                for c, w2 in cw.items():
                    if w1 * w2 > 0:
                        vg(names[c][k]).add([idx], w1 * w2, 'ADD')
    return names


def bind(objs, arm):
    for o in objs:
        o.parent = arm
        m = o.modifiers.new('Armature', 'ARMATURE')
        m.object = arm


def blend_copy(src, dst, f, allow, scale=None):
    """今の重みと、体から写した重みを混ぜる。f(位置) が 1 なら写した重みだけ（肩に掛かる布が腕についてくるように）"""
    from mathutils import kdtree
    kd = kdtree.KDTree(len(src.data.vertices))
    for v in src.data.vertices:
        kd.insert(v.co, v.index)
    kd.balance()
    sn = {g.index: g.name for g in src.vertex_groups}
    dn = {g.index: g.name for g in dst.vertex_groups}
    for v in dst.data.vertices:
        k = f(v.co)
        if k <= 0:
            continue
        old = {dn[g.group]: g.weight for g in v.groups}
        ws = {}
        for co, i, d in kd.find_n(v.co, 3):
            for g in src.data.vertices[i].groups:
                n = sn[g.group]
                if n in allow:
                    ws[n] = ws.get(n, 0) + g.weight / (d + .004)
        if scale:
            ws = scale(ws)
        tot = sum(ws.values())
        if tot <= 0:
            continue
        to = sum(old.values()) or 1
        new = {b: w / to * (1 - k) for b, w in old.items()}
        for b, w in ws.items():
            new[b] = new.get(b, 0) + w / tot * k
        for b, w in new.items():
            vg = dst.vertex_groups.get(b) or dst.vertex_groups.new(name=b)
            vg.add([v.index], w, 'REPLACE')


def mantle_chains(arm, ob, cy, chains, z_root, z_hem):
    """肩掛けに、ぐるりと鎖の骨を足す（ゲームの中で、遅れて揺れ、重さで垂れ、体や腕に当たると押し出される）。
    chains：[(角度（度、正面が 0、左腕の側が 90）, 親の骨), …]。角度は正面の合わせ目をはさむので、輪にはつながない。
    一本の鎖は、肩の高さ z_root から裾 z_hem まで、二本の骨と、裾の位置を示す短い先端の骨（重みなし）。
    重み：肩より上は今の重みのまま。下へ行くほど鎖の骨へ移し、裾では鎖だけにする"""
    co = [ob.matrix_world @ v.co for v in ob.data.vertices]
    ang = lambda p: math.atan2(p.x, -(p.y - cy)) % math.tau

    def point(a, z):
        """角度 a・高さ z の、布の面の上の点（近くの頂点の、中心からの距離の中央値）"""
        near = []
        for p in co:
            if abs(p.z - z) < .02:
                da = abs((ang(p) - a + math.pi) % math.tau - math.pi)
                if da < math.radians(14):
                    near.append(math.hypot(p.x, p.y - cy))
        near.sort()
        r = near[len(near) // 2] if near else .2
        return Vector((math.sin(a) * r, cy - math.cos(a) * r, z))

    zm = (z_root + z_hem) / 2
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode='EDIT')
    eb = arm.data.edit_bones
    names = []
    for c, (deg_, parent) in enumerate(chains):
        a = math.radians(deg_)
        ps = [point(a, z) for z in (z_root, zm, z_hem)]
        prev = eb[parent]
        chain = []
        for k in range(3):
            b = eb.new(f'mantle.{c}.{k}')
            b.head = ps[k]
            b.tail = ps[k + 1] if k < 2 else ps[2] + Vector((0, 0, -.03))
            b.parent = prev
            b.use_deform = k < 2
            b.align_roll(Vector((0, -1, 0)))
            prev = b
            chain.append(b.name)
        names.append(chain)
    bpy.ops.object.mode_set(mode='OBJECT')
    for pb in arm.pose.bones:
        pb.rotation_mode = 'QUATERNION'
    A = [math.radians(d) for d, _ in chains]
    gname = {g.index: g.name for g in ob.vertex_groups}
    vg = lambda n: ob.vertex_groups.get(n) or ob.vertex_groups.new(name=n)
    for v, p in zip(ob.data.vertices, co):
        s = (z_root - p.z) / (z_root - z_hem) * 2      # 鎖に沿った位置（骨 k の中ほどが k+0.5）
        if s <= -.5:
            continue
        s = min(s, 1.5)
        keep = max(0.0, 1 - abs(s + .5))
        rw = {k: max(0.0, 1 - abs(s - (k + .5))) for k in (0, 1)}
        a = ang(p)
        if a <= A[0]:
            cw = {0: 1.0}
        elif a >= A[-1]:
            cw = {len(A) - 1: 1.0}
        else:
            j = max(i for i in range(len(A)) if A[i] <= a)
            f = (a - A[j]) / (A[j + 1] - A[j])
            cw = {j: 1 - f, j + 1: f}
        old = {gname[g.group]: g.weight for g in v.groups}
        tot = sum(old.values()) or 1
        for n, w in old.items():
            vg(n).add([v.index], w / tot * keep, 'REPLACE')
        for k, w1 in rw.items():
            for c, w2 in cw.items():
                if w1 * w2 > 1e-4:
                    vg(names[c][k]).add([v.index], w1 * w2, 'ADD')
    return names
