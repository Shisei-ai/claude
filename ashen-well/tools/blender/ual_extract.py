"""Quaternius「Universal Animation Library」（CC0）の動きを、骨ごとの「世界での位置と向き」の表に書き出す。
使い方：python ual_extract.py AnimationLibrary_Godot_Standard.gltf data/ual.npz
（素材は https://quaternius.com または CC0 の写し https://github.com/J-Ponzo/gltf-universal-animation-library）

なぜ角度ではなく位置と向きで持つか：素材の人と主人公とでは、骨の長さも休みの姿勢（T 字と A 字）も違う。
角度をそのまま写すと手足の先がずれるので、「足首はどこ・手はどこを向く」という狙いに直してから、
主人公の骨で解き直す（hero_anim.retarget）。ここではその材料を、毎秒 30 コマで取り出すだけ。"""
import sys, bpy, numpy as np

CLIPS = ['Idle_Loop', 'Walk_Loop', 'Jog_Fwd_Loop', 'Sprint_Loop', 'Roll', 'Hit_Chest', 'Hit_Head', 'Death01',
         'Sword_Idle', 'Sword_Attack', 'Punch_Cross', 'Punch_Jab', 'Punch_Enter', 'Spell_Simple_Shoot', 'Spell_Simple_Enter',
         'Interact', 'PickUp_Table', 'Crouch_Idle_Loop', 'Jump_Land']


def main(src, out):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=src)
    arm = [o for o in bpy.data.objects if o.type == 'ARMATURE'][0]
    sc = bpy.context.scene
    names = [b.name for b in arm.data.bones]
    W = arm.matrix_world
    rest = np.array([[*(W @ b.head_local), *(W @ b.tail_local), *(W.to_quaternion() @ b.matrix_local.to_quaternion())] for b in arm.data.bones], np.float32)
    data = {'names': np.array(names), 'rest': rest}
    fps_src = sc.render.fps / sc.render.fps_base
    for cn in CLIPS:
        act = next(a for a in bpy.data.actions if a.name.split('|')[-1] == cn or a.name == cn)
        arm.animation_data.action = act
        f0, f1 = act.frame_range
        dur = (f1 - f0) / fps_src
        n = int(round(dur * 30)) + 1
        fr = np.zeros((n, len(names), 7), np.float32)
        for i in range(n):
            f = f0 + min(i / 30 * fps_src, f1 - f0)
            sc.frame_set(int(f), subframe=f - int(f))
            for j, nm in enumerate(names):
                pb = arm.pose.bones[nm]
                M = W @ pb.matrix
                fr[i, j, :3] = M.translation
                fr[i, j, 3:] = M.to_quaternion()
        data['clip:' + cn] = fr
        print(cn, n, 'コマ', round(dur, 2), '秒')
    np.savez_compressed(out, **data)


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
