"""布の物理で垂らす：上の縁を留め、重さで落とし、脚や鎧に当てて、本物のしわを作る。
1. 布を「平らに広げた形（rest）」で作る。rest の座標は後で布目（織りの模様）を描くのに使う
2. 留める点（ピン）に重み 1 の頂点グループを付ける。Blender の Cloth はそこを動かさない
3. 当たる物（脚・草摺など）に Collision を付け、数十コマ時を進める
4. 最後のコマの形を取り出して布の形にする（物理はもう要らない）"""
import bpy
import numpy as np


def _co(ob):
    a = np.zeros(len(ob.data.vertices) * 3, np.float32)
    ob.data.vertices.foreach_get('co', a)
    return a.reshape(-1, 3)


def store_rest(ob, name='rest'):
    """いまの頂点の位置を「rest」属性として覚える（描く時に布目の座標にする）"""
    if name in ob.data.attributes:
        ob.data.attributes.remove(ob.data.attributes[name])
    at = ob.data.attributes.new(name, 'FLOAT_VECTOR', 'POINT')
    at.data.foreach_set('vector', _co(ob).ravel())


def drape(ob, pin, colliders, frames=60, gravity=(0, 0, -9.81), mass=.5, stiff=20., bend=1.5, shrink=0., damp=5.,
          quality=8, coll_dist=.006, self_coll=False, thick=.008, rest_key=None, pin_stiff=1.0):
    """ob を布として落とす。pin：留める頂点ごとの重み（0..1、len = 頂点数）。
    gravity を体の方へ少し傾けると、濡れた布が体に貼り付く感じになる"""
    sc = bpy.context.scene
    vg = ob.vertex_groups.new(name='pin')
    for i, w in enumerate(pin):
        if w > 0:
            vg.add([i], float(w), 'REPLACE')
    cm = ob.modifiers.new('cloth', 'CLOTH')
    s = cm.settings
    s.quality = quality
    s.mass = mass
    s.tension_stiffness = s.compression_stiffness = stiff
    s.shear_stiffness = stiff * .5
    s.bending_stiffness = bend
    s.tension_damping = s.compression_damping = s.shear_damping = damp
    s.air_damping = 1.0
    s.vertex_group_mass = 'pin'
    s.pin_stiffness = pin_stiff
    s.shrink_min = shrink
    s.effector_weights.gravity = 1.0
    if rest_key:          # 平らに広げた形をばねの長さにする：寄せて置いた所は広がろうとして襞になる
        s.rest_shape_key = ob.data.shape_keys.key_blocks[rest_key]
    c = cm.collision_settings
    c.distance_min = coll_dist
    c.use_self_collision = self_coll
    c.self_distance_min = coll_dist * .7
    c.collision_quality = 6
    cm.point_cache.frame_start = 1
    cm.point_cache.frame_end = frames
    added = []
    for o in colliders:
        if not o.modifiers.get('Collision'):
            o.modifiers.new('Collision', 'COLLISION')
            added.append(o)
        o.collision.thickness_outer = thick
        o.collision.cloth_friction = 8.0
        o.collision.damping = .6
    g0 = tuple(sc.gravity)
    sc.gravity = gravity
    sc.use_gravity = True
    sc.frame_start, sc.frame_end = 1, frames
    for f in range(1, frames + 1):
        sc.frame_set(f)
    dg = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(dg)
    co = np.zeros(len(ev.data.vertices) * 3, np.float32)
    ev.data.vertices.foreach_get('co', co)
    # 形を写し取り、物理と形キーを外す
    ob.modifiers.remove(cm)
    if ob.data.shape_keys:
        if ob.data.shape_keys.animation_data:
            ob.data.shape_keys.animation_data_clear()
        ob.shape_key_clear()
    ob.data.vertices.foreach_set('co', co)
    ob.data.update()
    ob.vertex_groups.remove(vg)
    for o in added:
        o.modifiers.remove(o.modifiers['Collision'])
    sc.gravity = g0
    sc.frame_set(1)
    return ob


def proxy(name, trees, rays, nI, nJ, far=1.6, open_=(3, 7), blur=1.0, miss=None):
    """布が当たる「見えない面」。rays：行×列の (始点, 体へ向かう向き)。
    鎧は板の継ぎ目や脚の間に隙間があり、布がそこから潜り込む。そこで、外から体へ光を当てて一番外の面までの
    深さを測り、細い深い溝（隙間）を「開き」の処理（最小→最大のふるい）で埋め、ぼかした一枚の面にする"""
    from scipy.ndimage import grey_dilation, grey_erosion, gaussian_filter
    import armor as A
    D = np.full((nI, nJ), np.nan)
    for k, (c, d) in enumerate(rays):
        best = None
        for t in trees:
            h = t.ray_cast(c, d, far)
            if h[0] is not None and (best is None or h[3] < best):
                best = h[3]
        if best is not None:
            D[k // nJ, k % nJ] = best
    fill = np.nanmax(D) if miss is None else miss
    D = np.where(np.isnan(D), fill, np.minimum(D, fill))
    D = grey_dilation(grey_erosion(D, size=open_), size=open_)
    D = gaussian_filter(D, blur, mode='nearest')
    pts = [[rays[i * nJ + j][0] + rays[i * nJ + j][1] * float(D[i, j]) for j in range(nJ)] for i in range(nI)]
    o = A.grid_mesh(name, pts, uv=False)
    o.data.update()
    c, d = rays[(nI // 2) * nJ + nJ // 2]
    if o.data.polygons[(nI // 2) * (nJ - 1) + nJ // 2].normal.dot(d) > 0:     # 法線を布の側（光の始点の側）へ
        for p in o.data.polygons:
            p.flip()
    o.hide_render = True
    return o


def sheet(name, init, keep, goal, pin_rows=2, jitter=.005, inward=(0, 1, 0), seed=0, gather_frames=16):
    """布の格子を作る。init：行×列の点（最初の形＝広げた形）。goal：上の pin_rows 段を寄せる先（行×列）。
    寄せる動きは形キー（gather）の値を 0→1 と動かして表す：留めた点はこれに付いて動き、余った布が襞になる。
    返り値：(物, 留める重みのリスト)。rest 属性に最初の形を覚えておく（布目を描く座標）"""
    import bmesh, random
    import armor as A
    from mathutils import Vector
    o = A.grid_mesh(name, init, keep=keep)
    nJ = len(init[0])
    vg = o.vertex_groups.new(name='pinw')
    vg.add([i * nJ + j for i in range(pin_rows) for j in range(nJ)], 1.0, 'REPLACE')
    rj = random.Random(seed)
    inv = Vector(inward)
    for v in o.data.vertices:          # わずかに乱して、襞が揃いすぎないように（体から離す向きへ）
        v.co -= inv * rj.uniform(0, jitter)
        v.co.x += rj.uniform(-.002, .002)
    store_rest(o)
    o.shape_key_add(name='Basis')
    sk = o.shape_key_add(name='gather')
    for i in range(pin_rows):
        for j in range(nJ):
            sk.data[i * nJ + j].co = goal[i][j]
    sk.value = 0
    sk.keyframe_insert('value', frame=1)
    sk.value = 1
    sk.keyframe_insert('value', frame=gather_frames)
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS')
    bm.to_mesh(o.data)
    bm.free()
    gi = o.vertex_groups['pinw'].index
    pin = [next((g.weight for g in v.groups if g.group == gi), 0.0) for v in o.data.vertices]
    o.vertex_groups.remove(o.vertex_groups['pinw'])
    return o, pin
