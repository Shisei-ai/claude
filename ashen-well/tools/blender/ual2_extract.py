"""Quaternius「Universal Animation Library 2」（CC0）の動きを、ual.py が読める表に書き出す。
使い方：python ual2_extract.py UAL2_Standard.glb data/ual2.npz Sword_Regular_A,Sword_Regular_B,...
（素材は https://quaternius.com 。この作業場からは、CC0 の写しを置いた GitHub の
  NafisRayan/Animate-Rigged-Humanoid-No-Blender から取った）

UAL2 の配布物は Unreal 流の骨の名前（pelvis・spine_01・upperarm_l …）なので、
UAL1（Godot 版、Rigify 流の DEF- の名前）と同じ名前に読み替えてから書き出す。
骨の形（休みの姿勢＝T 字）は UAL1 と同じなので、ual.py の読み替えがそのまま使える。"""
import sys, bpy, numpy as np

MAP = {'root': 'root', 'pelvis': 'DEF-hips', 'spine_01': 'DEF-spine.001', 'spine_02': 'DEF-spine.002', 'spine_03': 'DEF-spine.003',
       'neck_01': 'DEF-neck', 'Head': 'DEF-head'}
for s, L in (('l', 'L'), ('r', 'R')):
    MAP.update({f'clavicle_{s}': f'DEF-shoulder.{L}', f'upperarm_{s}': f'DEF-upper_arm.{L}', f'lowerarm_{s}': f'DEF-forearm.{L}',
                f'hand_{s}': f'DEF-hand.{L}', f'thigh_{s}': f'DEF-thigh.{L}', f'calf_{s}': f'DEF-shin.{L}', f'foot_{s}': f'DEF-foot.{L}',
                f'ball_{s}': f'DEF-toe.{L}'})
    for f in ('index', 'middle', 'pinky', 'ring'):
        for k in (1, 2, 3):
            MAP[f'{f}_0{k}_{s}'] = f'DEF-f_{f}.0{k}.{L}'
    for k in (1, 2, 3):
        MAP[f'thumb_0{k}_{s}'] = f'DEF-thumb.0{k}.{L}'


def main(src, out, clips):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=src)
    arm = [o for o in bpy.data.objects if o.type == 'ARMATURE'][0]
    sc = bpy.context.scene
    bones = [b for b in arm.data.bones if b.name in MAP]
    names = [MAP[b.name] for b in bones]
    W = arm.matrix_world
    rest = np.array([[*(W @ b.head_local), *(W @ b.tail_local), *(W.to_quaternion() @ b.matrix_local.to_quaternion())] for b in bones], np.float32)
    data = {'names': np.array(names), 'rest': rest}
    fps_src = sc.render.fps / sc.render.fps_base
    for cn in clips:
        act = next(a for a in bpy.data.actions if a.name.split('|')[-1] == cn or a.name == cn)
        arm.animation_data.action = act
        f0, f1 = act.frame_range
        dur = (f1 - f0) / fps_src
        n = int(round(dur * 30)) + 1
        fr = np.zeros((n, len(bones), 7), np.float32)
        for i in range(n):
            f = f0 + min(i / 30 * fps_src, f1 - f0)
            sc.frame_set(int(f), subframe=f - int(f))
            for j, b in enumerate(bones):
                M = W @ arm.pose.bones[b.name].matrix
                fr[i, j, :3] = M.translation
                fr[i, j, 3:] = M.to_quaternion()
        data['clip:' + cn] = fr
        print(cn, n, 'コマ', round(dur, 2), '秒')
    np.savez_compressed(out, **data)


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2], sys.argv[3].split(','))
