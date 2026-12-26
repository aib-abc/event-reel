"""Package a verified dossier, the two films and a portable share folder."""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

sys.dont_write_bytecode = True
from evidence import MODES, digest, pictures, require, validate

ASSETS = Path(__file__).resolve().parents[1] / "assets"
WEB = ("index.html", "style.css", "app.js")
KINDS = {"story":40, "guide":28}

def encode(obj):
    return json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False)

def external(args):
    return subprocess.run([str(a) for a in args], check=True,
                          stdin=subprocess.DEVNULL,stdout=subprocess.PIPE).stdout

def add_audio(out, key, track):
    if not track:
        return
    require(track.is_file(),f"找不到音轨 {track}")
    sec=KINDS[key]
    original=out/(key+".mp4")
    temp=out/(key+"-sound.mp4")
    # Never loop short music without permission. Pad the remaining time with silence.
    external(["ffmpeg","-hide_banner","-loglevel","error","-nostdin","-i",original,"-i",track,
              "-map","0:v:0","-map","1:a:0","-map_metadata","-1","-c:v","copy",
              "-af",f"atrim=duration={sec},loudnorm=I=-16:TP=-1.5:LRA=10,apad,afade=t=out:st={sec-.5}:d=0.48",
              "-c:a","aac","-b:a","192k","-ar","48000","-t",sec,"-movflags","+faststart",temp])
    temp.replace(original)

def review_video(directory, site, key, data, preview):
    """Check timing, resolution, cited file coverage and actual decoded frames."""
    import cv2
    from PIL import Image, ImageDraw
    movie=site/(key+".mp4")
    info=json.loads(external(["ffprobe","-v","error","-of","json","-show_streams",movie]))
    stream=next(s for s in info["streams"] if s["codec_type"]=="video")
    duration=float(stream["duration"])
    require(abs(duration-KINDS[key])<.16, f"{key} 片长异常")
    require(stream["codec_name"]=="h264" and stream["width"]*9==stream["height"]*16
            and (preview or stream["width"]>=1920), f"{key} 编码或尺寸不符合预期")
    mapping={s["file"]:s for s in pictures(data)}
    frames=json.loads((directory/(key+".frames.json")).read_text(encoding="utf-8-sig"))
    require(isinstance(frames,list) and frames, f"{key} 缺少实图镜头清单")
    platforms=set()
    cap=cv2.VideoCapture(str(movie))
    try:
        require(cap.isOpened(),f"无法打开 {key} 成片")
        proof=Image.new("RGB",(1280,390*((len(frames)+1)//2)),"#eff9f3")
        draw=ImageDraw.Draw(proof)
        for i,entry in enumerate(frames):
            sec=float(entry["t"])
            names=entry["files"]
            require(0<=sec<duration and isinstance(names,list) and names, "抽帧时间或引用图片无效")
            for n in names:
                require(n in mapping, f"{key} 引用了未审核的图片 {n}")
                platforms.add(mapping[n]["platform"])
            cap.set(cv2.CAP_PROP_POS_MSEC,sec*1000)
            ok,frame=cap.read()
            require(ok and frame.std()>5, f"{key} 在 {sec:g}s 出现空帧或损坏")
            pos=(640*(i%2),390*(i//2))
            im=Image.fromarray(cv2.cvtColor(frame,cv2.COLOR_BGR2RGB))
            proof.paste(im.resize((640,360),Image.Resampling.LANCZOS),pos)
            draw.text((pos[0]+8,pos[1]+368),f"{sec:05.2f} s   "+", ".join(names)[:89],fill="#103b40")
        require(platforms==set(data["platforms"]),f"{key} 没有涵盖所有指定平台")
        proof.save(directory/(key+"-review.jpg"),quality=94)
    finally:
        cap.release()

def generate_site(target, root, data, args):
    site=target/"site"
    site.mkdir()
    (site/"evidence").mkdir()
    for name in WEB:
        shutil.copyfile(ASSETS/name,site/name)
    ledger=[]
    for item in data["timeline"]:
        for shot in item["shots"]:
            rel=shot["file"]
            shutil.copyfile(root/rel,site/rel)
            require(digest(site/rel)==shot["sha256"], "截图核对后发生变化，请再次确认")
            ledger.append(dict(node=item["id"],title=item["title"],at=item["at"],timeKind=item["timeKind"],**shot))
    (site/"sources.json").write_text(encode(ledger),encoding="utf-8")
    with zipfile.ZipFile(site/"screenshots.zip","w",compression=zipfile.ZIP_DEFLATED) as z:
        z.write(site/"sources.json","sources.json")
        lines=[]
        for r in ledger:
            z.write(site/r["file"],r["file"])
            typ={"page":"页面截图","archive":"原页存档","user":"用户提供"}[r["kind"]]
            lines.append("\n".join([r["file"],r["title"],r["caption"],typ+"  "+r["capturedAt"],r["url"]]))
        z.writestr("来源与时间.txt",("\n\n".join(lines)+"\n").encode("utf-8-sig"))
    data["videos"]={}
    for kind in (() if args.web_only else KINDS):
        import motion
        print(f"Rendering {kind} ...",flush=True)
        motion.render(data,root,target,kind,preview=args.preview)
        filename=kind+".mp4"
        add_audio(target,kind,getattr(args,kind+"_music"))
        (target/filename).replace(site/filename)
        data["videos"][kind]=filename
        review_video(target,site,kind,data,args.preview)
    (site/"data.json").write_text(encode(data),encoding="utf-8")
    (site/"data.js").write_text("window.EVENT_DATA="+encode(data)+";\n",encoding="utf-8")
    # Do not include the research directory, browser profile, keys or editorial notes.
    allowed=[*WEB,"data.js","data.json","sources.json","screenshots.zip",
             *data["videos"].values(),*(s["file"] for s in pictures(data))]
    require({p.relative_to(site).as_posix() for p in site.rglob("*") if p.is_file()}==set(allowed),
            "发布目录有意外文件")
    files={rel:digest(site/rel) for rel in allowed}
    (target/"checksums.json").write_text(encode(files),encoding="utf-8")
    if not args.preview:
        with zipfile.ZipFile(target/"share.zip","w",compression=zipfile.ZIP_DEFLATED,compresslevel=2) as z:
            for rel in allowed:
                z.write(site/rel,rel)
            if data.get("shareUrl"):
                z.writestr("专题链接.txt",data["shareUrl"]+"\n")

def verify(out, manifest, mode=None):
    site=out/"site"
    data=validate(manifest,mode)
    received=json.loads((site/"data.json").read_text(encoding="utf-8"))
    videos=received.pop("videos")
    require(received==data,"页面与当前清单不一致，请重新构建")
    require(videos=={} or videos=={k:k+".mp4" for k in KINDS},"缺少短片")
    files=json.loads((out/"checksums.json").read_text(encoding="utf-8"))
    require(set(files)=={p.relative_to(site).as_posix() for p in site.rglob("*") if p.is_file()},
            "发布目录文件清单发生变化")
    for rel,sha in files.items():
        require(digest(site/rel)==sha, "发布文件发生变化 "+rel)
    with zipfile.ZipFile(site/"screenshots.zip") as z:
        require(z.testzip() is None and {n for n in z.namelist() if n.startswith("evidence/")}==
                {s["file"] for s in pictures(data)}, "截图包损坏或不完整")
    if (out/"share.zip").exists():
        with zipfile.ZipFile(out/"share.zip") as z:
            require(z.testzip() is None and set(files)<=set(z.namelist()), "分享包损坏或不完整")
    print("Verified:",len(files),"files,",len(videos),"films")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=["check","build","verify"])
    p.add_argument("case",type=Path,help="Path to case.json")
    p.add_argument("--platform",choices=MODES,help="Enforce an exact source scope")
    p.add_argument("--out",type=Path)
    group=p.add_mutually_exclusive_group()
    group.add_argument("--web-only",action="store_true",help="Website without players")
    group.add_argument("--preview",action="store_true",help="Low-res test, no share.zip")
    p.add_argument("--story-music",type=Path)
    p.add_argument("--guide-music",type=Path)
    args=p.parse_args()
    source=args.case.resolve()
    data=validate(source,args.platform)
    print("Sources verified:",", ".join(data["platforms"]),len(data["timeline"]),"events,",
          len(pictures(data)),"unique captures")
    if args.action=="check":
        return
    if not args.out:
        p.error("build and verify require --out")
    out=args.out.resolve()
    if args.action=="verify":
        return verify(out,source,args.platform)
    require(not out.exists(),"输出目录已存在，请使用新的版本名。不会覆盖已发布版本")
    require(source.parent/"evidence" not in out.parents and out!=source.parent/"evidence",
            "输出目录不能放入截图目录")
    root=Path(__file__).resolve().parents[1]
    require(out!=root and root not in out.parents,"请将构建目录放在用户项目，不要写入 Skill 自身")
    if not args.web_only:
        for app in ["ffmpeg","ffprobe"]:
            require(shutil.which(app),f"找不到 {app}")
    out.parent.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory(prefix=".reel-",dir=str(out.parent)) as work:
        stage=Path(work)/"deliverable"
        stage.mkdir()
        generate_site(stage,source.parent,data,args)
        verify(stage,source,args.platform)
        stage.rename(out)
    print("Ready for visual review:",out)

if __name__=="__main__":
    try:
        main()
    except (ValueError,FileNotFoundError,ImportError,KeyError,TypeError,OSError,subprocess.CalledProcessError) as e:
        print("STOP:",e,file=sys.stderr)
        sys.exit(2)
