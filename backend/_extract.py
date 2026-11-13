"""抽帧脚本：从用户提供的视频提取K线界面帧。用完即删。"""
import imageio_ffmpeg
import imageio.v2 as imageio
import os
import sys

try:
    r = imageio.get_reader(r"C:\下载\xwechat_files\wxid_1yoalbdprhcy22_df7c\msg\video\2026-11\3588f53ae0f6cc29f38b58b025817734.mp4")
except Exception as e:
    print("打开失败:", type(e).__name__, str(e)[:200])
    sys.exit(1)

meta = r.get_meta_data()
print("时长:", meta.get("duration"), "尺寸:", meta.get("size"))
outdir = r"C:\Users\huhan\WorkBuddy\2026-11-07-14-48-24\vidframes"
os.makedirs(outdir, exist_ok=True)
dur = meta.get("duration") or 20
ok = 0
for i in range(8):
    t = min(dur * i / 8 + 0.3, dur - 0.1)
    try:
        frame = r.get_data(int(t * 25))
        imageio.imwrite(outdir + f"\\f{i}.jpg", frame)
        ok += 1
        print(f"帧{i} @ {t:.1f}s OK")
    except Exception as e:
        print(f"帧{i}:", type(e).__name__, str(e)[:100])
print(f"完成 {ok}/8")
