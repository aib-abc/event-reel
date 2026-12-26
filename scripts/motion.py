"""Kinetic editorial films composed from reviewed captures. No network access."""
import json
import math
import os
import re
import shutil
import subprocess
import tempfile
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

from PIL import Image, ImageDraw, ImageFont

INK, GREEN, MUTED = "#103b40", "#007562", "#496e71"
LILAC, MINT, VIOLET, RED = "#bcaefa", "#83e8c5", "#6047ad", "#ff7957"
LIGHT = "#fffffa"
PLAT = {"x": "X", "bilibili": "B 站"}
BJ = timezone(timedelta(hours=8))


def _date(value, fmt="%m.%d   %H:%M"):
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(BJ).strftime(fmt)


def _ease(x):
    return 1 - (1 - max(0, min(1, x))) ** 4


def _smooth(x):
    x = max(0, min(1, x))
    return x*x*(3-2*x)


def _fontpath():
    windows = Path(os.getenv("WINDIR", "C:/Windows")) / "Fonts"
    paths = [os.environ.get("EVENT_REEL_FONT"),
             windows / "Noto Sans SC Bold (TrueType).otf", windows / "msyhbd.ttc",
             "/System/Library/Fonts/PingFang.ttc",
             "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
             "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc"]
    for path in paths:
        if path and Path(path).is_file():
            return str(path)
    raise RuntimeError("Set EVENT_REEL_FONT to a CJK-capable TTF/OTF/TTC font.")


def _qr(url, maxsize):
    try:
        import qrcode
    except ImportError:
        try:
            import cv2
            matrix = cv2.QRCodeEncoder_create().encode(url)
        except (ImportError, AttributeError) as e:
            raise RuntimeError("Install qrcode to render the share code.") from e
        code = Image.fromarray(matrix).convert("1")
    else:
        code = qrcode.make(url, border=4, box_size=1).get_image().convert("1")
    border = 4
    n = code.width + border*2
    side = n * (maxsize//n)
    if side < n*2:
        raise ValueError("Use a shorter verified public link for the QR code.")
    box = Image.new("1", (n, n), 1)
    box.paste(code, (border, border))
    return box.resize((side, side), Image.Resampling.NEAREST).convert("RGB")


def _choose(data, kind):
    """Keep first and latest nodes. Never drop an entire requested channel."""
    nodes = data["timeline"]
    if not nodes or not data["platforms"]:
        raise ValueError("No timeline or source platforms")
    for node in nodes:
        if not node["shots"]:
            raise ValueError("Missing screenshots in " + node["id"])
    allshots = [(i, shot) for i, n in enumerate(nodes) for shot in n["shots"]]
    sources = {s["platform"] for _, s in allshots}
    if sources != set(data["platforms"]):
        raise ValueError("Platform mismatch in the video source list")
    k = min(len(nodes), 9)
    focus = [i for i, n in enumerate(nodes) if n.get("feature")]
    ids = {0, len(nodes)-1, *focus}
    for platform in data["platforms"]:
        if not any(s["platform"] == platform and i in ids for i, s in allshots):
            ids.add(next(i for i, s in reversed(allshots) if s["platform"] == platform))
    if kind=="story" and len(ids)>k:
        raise ValueError("首尾、重点与平台覆盖合计超过 9 个节点，请精简重点或拆为多集。")
    targets = [round(i*(len(nodes)-1)/max(1, k-1)) for i in range(k)]
    for i in sorted(targets, key=lambda i: min(abs(i-j) for j in ids), reverse=True):
        if len(ids)>=k:
            break
        ids.add(i)
    splash = (focus[0],nodes[focus[0]]["shots"][0]) if focus else allshots[len(allshots)//3]
    def pair(i):
        shots = nodes[i]["shots"]
        other = next((s for s in shots if s["platform"] != shots[0]["platform"]), None)
        if other is None and len(shots)>1:
            other = shots[1]
        return [(i, shots[0])] + ([(i, other)] if other else [])
    first, last = allshots[0], (len(nodes)-1, nodes[-1]["shots"][0])
    if kind == "story":
        plans = [("intro", [splash])]
        for i in sorted(ids):
            plans.append(("event", pair(i)))
        # Sparse stories get room to read the other actual captures in the post.
        if len(ids) <= 2:
            used = [s["file"] for _, group in plans for _, s in group]
            extra = [(i,s) for i,s in allshots if s["file"] not in used][:3]
            plans.extend(("detail", [p]) for p in extra)
            if len(plans) < 4:
                plans.append(("detail", [allshots[-1]]))
        return plans + [("outro", [last])]
    picked = [next(p for p in reversed(allshots) if p[1]["platform"] == platform)
              for platform in data["platforms"]]
    source = next(((i,n["shots"][0]) for i,n in reversed(list(enumerate(nodes)))
                   if n["timeKind"]=="published" and n["shots"][0]["kind"]=="page"),last)
    if len(picked)==2:
        matched = next((pair(i) for i in reversed(range(len(nodes))) if len({s["platform"] for s in nodes[i]["shots"]})==2),None)
        if matched:
            picked = matched
    return [("intro", [splash]), ("order", [first, last] if len(nodes) > 1 else [first]),
            ("filters" if len(picked) == 2 else "album", picked),
            ("detail", [allshots[len(allshots)//2]]), ("source", [source]),
            ("share" if data.get("shareUrl") else "download", [allshots[len(allshots)//4]]),
            ("close", [last])]


class _Movie:
    def __init__(self, data, root, kind, preview):
        self.data, self.root, self.kind = data, root, kind
        self.plans = _choose(data, kind)
        self.fps = 12 if preview else 30
        self.seconds = 40 if kind == "story" else 28
        self.length = self.seconds/len(self.plans)
        self.scale = 0.5 if preview else 1
        self.size = self.xy(1920, 1080)
        self.fontpath = _fontpath()
        self.font = lru_cache(160)(self._font)
        self.label = lru_cache(180)(self._label)
        self.panel = lru_cache(6)(self._panel)
        self.wrap = lru_cache(100)(self._wrap)
        self.bg = self._background()
        self.qr = _qr(data["shareUrl"], self.p(330)) if kind == 'guide' and data.get('shareUrl') else None

    def p(self, n):
        return round(n*self.scale)

    def xy(self, *coords):
        return tuple(self.p(n) for n in coords)

    def _font(self, size):
        return ImageFont.truetype(self.fontpath, self.p(size))

    def _label(self, txt, size, color, bound):
        while size > 14 and self.font(size).getlength(txt) > self.p(bound):
            size -= 2
        f = self.font(size)
        if f.getlength(txt) > self.p(bound):
            raise ValueError("Shorten display text: " + txt[:42])
        x, y, x2, y2 = f.getbbox(txt)
        im = Image.new("RGBA", (x2-x+6, y2-y+6))
        ImageDraw.Draw(im).text((3-x, 3-y), txt, font=f, fill=color)
        return im

    def text(self, im, text, x, y, size, color=INK, width=680, align=0, reveal=1):
        if not text or reveal <= 0:
            return 0
        label = self.label(text, size, color, width)
        left = self.p(x) - round(align*label.width)
        top = self.p(y) - label.height//2
        if reveal < 1:
            top += self.p(size*0.55*(1-reveal))
            label = label.crop((0, 0, max(1, round(label.width*reveal)), label.height))
        im.paste(label, (left, top), label)
        return label.width/self.scale

    def _wrap(self, text, size, width, maxrows):
        while size >= 20:
            f = self.font(size)
            rows, row, overflow = [], "", False
            # Preserve handles, BVs, dates, timestamps and closing punctuation.
            parts = re.findall(r"\n|[@#]?[a-zA-Z0-9_]+(?:[:./-][a-zA-Z0-9_]+)*|.",text)
            tokens=[]
            for part in parts:
                if part in "。！？、：，）】》”」；…,.!?" and tokens and tokens[-1]!="\n":
                    tokens[-1]+=part
                elif tokens and tokens[-1] in ("【","《","“","（","「"):
                    tokens[-1]+=part
                else:
                    tokens.append(part)
            for token in tokens:
                if token=="\n":
                    if row.strip():
                        rows.append(row.strip())
                    row=""
                    continue
                if f.getlength(token)>self.p(width):
                    overflow=True
                    break
                if row and f.getlength(row+token)>self.p(width):
                    if row.strip():
                        rows.append(row.strip())
                    row=""
                if token.strip() or row:
                    row+=token
            if overflow:
                size-=2
                continue
            if row.strip():
                rows.append(row.strip())
            if len(rows) <= maxrows:
                if len(rows)>1 and len(rows[-1]) < 3 and size>28:
                    size-=2
                    continue
                if len(rows)==2 and "\n" not in text:
                    for sep in ("，", "、", "。", " "):
                        split = text.find(sep)+1
                        if split and split<len(text) and max(map(f.getlength, [text[:split],text[split:]])) <= self.p(width):
                            rows=[text[:split].strip(), text[split:].strip()]
                            break
                return rows, size
            size -= 2
        raise ValueError("Shorten the film text: " + text[:42])

    def _background(self):
        tile = Image.new("RGB", (2, 2))
        tile.putdata([(255,249,233), (229,251,247), (247,250,245), (207,246,230)])
        im = tile.resize(self.size, Image.Resampling.BILINEAR)
        d = ImageDraw.Draw(im, "RGBA")
        for x in range(0, 1920, 64):
            d.line(self.xy(x,0,x,1080), (18,62,66,10))
        for y in range(0, 1080, 64):
            d.line(self.xy(0,y,1920,y), (18,62,66,10))
        for y in (130, 978):
            d.line(self.xy(90,y,1830,y), (18,62,66,58), 1)
        for j,col in enumerate([INK, GREEN, MINT]):
            x = 90+21*j
            d.polygon([self.xy(x+i, 52+y) for i,y in
                       [(0,0),(17,0),(32,25),(17,50),(0,50),(15,25)]], fill=col)
        self.text(im,"逐帧",178,76,45)
        self.text(im,"事件梳理" if self.kind=="story" else "功能演示",320,77,33,GREEN)
        self.text(im,"资料截至 "+_date(self.data["checkedAt"], "%Y.%m.%d   %H:%M")+"  北京时间",
                  1830,77,28,MUTED,790,1)
        self.text(im,self.data["title"],90,1025,28,MUTED,1290)
        return im


    def _panel(self, file, platform, caption, kind, when, big):
        with Image.open(self.root / file) as src:
            pix = src.convert("RGBA")
            img = Image.new("RGB", pix.size, "white")
            img.paste(pix, mask=pix.getchannel("A"))
        maxw, maxh = (1450,486) if big else (960,579)
        ratio = min(self.p(maxw)/img.width, self.p(maxh)/img.height)
        img = img.resize((round(img.width*ratio),round(img.height*ratio)), Image.Resampling.LANCZOS)
        width = max(img.width/self.scale+46, 650)
        height = img.height/self.scale+123
        plate = Image.new("RGBA", self.xy(width+20,height+23))
        d = ImageDraw.Draw(plate)
        accent = LILAC if platform == "x" else MINT
        pen = VIOLET if platform == "x" else GREEN
        tint = "#eeeaff" if platform == "x" else "#dff9ed"
        for offset,color in ((15,accent),(0,"white")):
            d.rounded_rectangle(self.xy(offset,offset,width+offset,height+offset), self.p(26),
                                fill=color, outline=INK, width=max(1,self.p(3)))
        d.rounded_rectangle(self.xy(24,21,127,74), self.p(26), fill=tint)
        self.text(plate, PLAT[platform], 75,47,30,pen,93,.5)
        qualifier = {"archive":"存档","user":"提供","page":"截图"}[kind]
        short = caption.removeprefix(PLAT[platform]+" · ")
        if len(short)>int((width-455)/19):
            short = short[:int((width-455)/19)-1]+"…"
        self.text(plate, short, 147,47,30,INK,width-450)
        self.text(plate, qualifier+"  "+_date(when), width-28,47,27,MUTED,258,1)
        d.line(self.xy(25,88,width-25,88), fill="#dce6e4", width=max(1,self.p(2)))
        plate.paste(img, ((self.p(width)-img.width)//2,self.p(98)))
        return plate

    def _orbit(self, d, x, y, t):
        for j in range(3):
            r = 303+j*33
            a = t*.47 * (-1)**j + j*1.82
            d.arc(self.xy(x-r,y-r,x+r,y+r),math.degrees(a),math.degrees(a)+266,
                  fill="#a4d7c6",width=max(1,self.p(2)))
            xx, yy = x+r*math.cos(a),y+r*math.sin(a)
            d.ellipse(self.xy(xx-11,yy-11,xx+11,yy+11),fill=[RED,GREEN,LILAC][j])

    def _card(self, im, shot, dt, dur, large):
        panel = self.panel(*(shot[k] for k in ("file","platform","caption","kind","capturedAt")),large)
        q = _ease(dt/min(.66,dur*.28))
        z = _smooth((dt/dur-.85)/.15)
        width, height = panel.size
        scale = (1-.12*(1-q)-.04*z) if not large else (.8+.2*q-.07*z)
        if scale != 1:
            panel = panel.resize((round(width*scale),round(height*scale)),Image.Resampling.BILINEAR)
        x = (960 if large else 1304) + 216*(1-q) - 70*z
        y = (629 if large else 545) + 97*(1-q)-13*z+4*math.sin(dt*2)
        im.paste(panel,(self.p(x)-panel.width//2,self.p(y)-panel.height//2),panel)

    def _copy(self, scene, index, shot):
        data, node = self.data, self.data["timeline"][index]
        plat = PLAT[shot["platform"]]
        if node["timeKind"]=="edited":
            when="编辑   "+_date(node["at"])
        elif shot.get("postedAt"):
            when="发布   "+_date(shot["postedAt"])
        else:
            stamp="核对" if node["timeKind"]=="checked" else ("节点" if len(node["shots"])>1 else "发布")
            when=stamp+"   "+_date(node["at"])
        if scene=="intro":
            return (" × ".join(PLAT[k] for k in data["platforms"]), data["title"],
                    data.get("subtitle") or ("事件时间线" if self.kind=="story" else "打开专题看原帖"))
        if scene=="event":
            head = node["title"] if len(node["title"])<=46 else node["short"]
            body = node["short"] if node["short"] != head else shot["caption"]
            return (when, head, body)
        if scene=="outro":
            return ("最新记录    /    "+when,"看原帖，查进展",node["short"])
        if scene=="order":
            return ("01   /   时间线","按时间看进展",when)
        if scene=="filters":
            detail = plat+"   ·   "+when if shot.get("postedAt") else shot["caption"]
            return ("02   /   来源筛选","切换平台，核对原话",detail)
        if scene=="source":
            return ("04   /   原始链接","回到原帖核对",plat+"   ·   "+when)
        if scene=="share":
            return ("05   /   分享","复制专题链接",urlsplit(data["shareUrl"]).netloc)
        if scene=="close":
            if self.qr is not None:
                return ("逐帧   /   "+data["title"],"扫码查看专题","")
            return ("逐帧   /   截图集","查看全部记录",data["title"])
        if scene=="album":
            return ("02   /   "+plat,"浏览原帖截图",shot["caption"])
        if scene=="download":
            return ("05   /   下载","保存全部截图",shot["caption"])
        raise ValueError(scene)

    def _action(self, im, scene, shot, dt):
        d = ImageDraw.Draw(im)
        if scene=="close" and self.qr is not None:
            im.paste(self.qr,self.xy(101,574))
            return
        labels = {"source":"原始链接","share":"复制链接","album":"浏览截图",
                  "order":"最新在前","download":"下载截图包","filters":PLAT[shot["platform"]]}
        if scene not in labels or self.kind != "guide":
            return
        y=790
        x=102
        choices = ["全部"]+[PLAT[k] for k in self.data["platforms"]] if scene=="filters" else [labels[scene]]
        bw = 167 if len(choices)>1 else 298
        for j,label in enumerate(choices):
            selected = label==labels[scene]
            xx=x+j*(bw+10)
            if selected:
                target = xx+bw-48
            d.rounded_rectangle(self.xy(xx,y,xx+bw,y+84),self.p(39),
                                fill=GREEN if selected else LIGHT, outline=INK,width=max(1,self.p(2)))
            self.text(im,label,xx+bw/2,y+40,36,LIGHT if selected else INK,bw-30,.5)
        q = _smooth((dt-.24)/.68)
        cx, cy = target+113*(1-q), y+58+65*(1-q)
        ring=(dt-.9)/.49
        if 0<ring<1:
            r=74*ring
            d.ellipse(self.xy(cx-r,cy-r,cx+r,cy+r),outline=RED,width=max(1,self.p(6*(1-ring))))
        points=[self.xy(cx+a,cy+b) for a,b in [(0,0),(8,65),(23,48),(39,75),(51,67),(36,43),(61,40),(0,0)]]
        d.polygon(points,fill="white")
        d.line(points,fill=INK,width=max(1,self.p(4)),joint="curve")

    def _words(self, im, scene, index, shot, dt):
        d = ImageDraw.Draw(im)
        if scene == "detail":
            text = "03   /   点开截图，放大阅读" if self.kind=="guide" else self.data["timeline"][index]["title"].replace("\n"," ")
            self.text(im,text,960,240,73,INK,1610,.5,_ease(dt/.66))
            return
        tag, headline, sub = self._copy(scene,index,shot)
        headline=" ".join(headline.split())
        sub=" ".join(sub.split())
        size = 115 if scene in ("intro","close","outro") else 91
        lines,size = self.wrap(headline,size,629,2 if self.kind=="guide" or scene=="intro" else 3)
        top = 293 if self.kind=="guide" else 334
        if scene=="close" and self.qr is not None:
            top=230
        if len(tag)>38:
            tag=tag[:37]+"…"
        self.text(im,tag,101,top-44,38,VIOLET if shot["platform"]=="x" else GREEN,636,
                  reveal=_ease((dt+.12)/.49))
        y=top+size*.68
        for i,line in enumerate(lines):
            col = GREEN if i==len(lines)-1 else INK
            w = self.text(im,line,95,y,size,col,653,reveal=_ease((dt-.05-i*.12)/.62))
            y += size*1.24
        y -= size*.53
        q=_ease((dt-.55)/.54)
        if q>0:
            x=99+max(0,w-6)*q
            d.polygon([self.xy(a,b) for a,b in [(96,y+4),(x*.39+59,y-7),(x,y),(x-7,y+10),(98,y+13)]],fill=RED)
        if sub:
            maxh = (752 if self.kind=="guide" else 908)-y-48
            if scene=="share":
                self.text(im,sub,100,y+91,40,MUTED,645,reveal=_ease((dt-.55)/.65))
                return
            rows, small = self.wrap(sub,min(48, max(25, int(maxh/3.9))),635,3)
            for i,line in enumerate(rows):
                self.text(im,line,100,y+47+small*(.56+i*1.41),small,MUTED,645,
                          reveal=_ease((dt-.55-i*.1)/.65))

    def _wipe(self, d, index, x):
        if abs(x) >= .32:
            return
        q = _smooth(1-abs(x)/.32)
        shift = 2420*(1-q)*(-1 if x<0 else 1)
        sign = 1 if index%2 else -1
        for off, col in [(130,GREEN),(-132,INK),(80,RED),(-66,LIGHT),(0,MINT if index%2 else LILAC)]:
            a=shift+off
            points=[self.xy(960+sign*(a+i),y) for i,y in
                    [(-1000,0),(1350,0),(1020,1080),(-1340,1080)]]
            d.polygon(points,fill=col)
        for j in range(3):
            cx=825+sign*shift+91*j
            d.polygon([self.xy(cx+i,443+y) for i,y in [(0,0),(64,0),(123,97),(64,194),(0,194),(60,97)]],
                      fill=[LIGHT,GREEN,INK][j])

    def frame(self, t):
        im = self.bg.copy()
        d = ImageDraw.Draw(im)
        i = min(len(self.plans)-1, int(t/self.length))
        scene, group = self.plans[i]
        seg = self.length/len(group)
        local = t - self.length*i
        part = min(len(group)-1, int(local/seg))
        dt = local-part*seg
        index, shot = group[part]
        self._orbit(d,1304,545,t)
        self._card(im, shot,dt,seg,scene=="detail")
        self._words(im,scene,index,shot,dt if scene in ("filters","order") else local)
        self._action(im,scene,shot,dt)
        d.line(self.xy(90,978,90+1740*t/self.seconds,978),fill=GREEN,width=self.p(5))
        for j in range(len(self.plans)+1):
            cx=90+j*1740/len(self.plans)
            d.ellipse(self.xy(cx-7,971,cx+7,985),fill=GREEN if j<=i else "#9fc7be")
        self.text(im,f"00:{int(t):02d}    /    00:{self.seconds}",1830,1025,29,MUTED,372,1)
        if i and local<.32:
            self._wipe(d,i,local)
        elif i+1<len(self.plans) and local>self.length-.32:
            self._wipe(d,i+1,local-self.length)
        return im

    def frames(self):
        return [{"t": round(self.length*(i+(j+.62)/len(group)),3), "files":[shot["file"]]}
                for i,(_,group) in enumerate(self.plans) for j,(_,shot) in enumerate(group)]



def render(data, root, out, kind, *, preview=False):
    """Render one complete silent video plus the corresponding image sampling plan."""
    if kind not in ("story", "guide"):
        raise ValueError("kind must be story or guide")
    root, out = Path(root).resolve(), Path(out)
    if not shutil.which("ffmpeg"):
        raise RuntimeError("FFmpeg must be on PATH.")
    for node in data["timeline"]:
        for shot in node["shots"]:
            path=(root/shot["file"]).resolve()
            if not path.is_relative_to(root) or shot.get("reviewed") is not True:
                raise ValueError("Only local, reviewed screenshots can be rendered")
            with Image.open(path) as img:
                img.load()
    movie = _Movie(data, root, kind, preview)
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        video = Path(tmp)/(kind+".mp4")
        manifest = Path(tmp)/(kind+".frames.json")
        cmd = ["ffmpeg","-hide_banner","-loglevel","error","-f","rawvideo","-pix_fmt","rgb24",
               "-s","%dx%d"%movie.size,"-r",str(movie.fps),"-i","pipe:0","-an",
               "-vf","scale=out_color_matrix=bt709:out_range=tv,format=yuv420p",
               "-colorspace","bt709","-color_primaries","bt709","-color_trc","bt709",
               "-c:v","libx264","-crf","19" if preview else "16","-preset","veryfast",
               "-threads","4","-movflags","+faststart",str(video)]
        with subprocess.Popen(cmd, stdin=subprocess.PIPE) as encoder:
            try:
                for n in range(movie.fps*movie.seconds):
                    encoder.stdin.write(movie.frame(n/movie.fps).tobytes())
                encoder.stdin.close()
                if encoder.wait():
                    raise RuntimeError("Video encoding failed")
            except BaseException:
                if encoder.poll() is None:
                    encoder.kill()
                raise
        manifest.write_text(json.dumps(movie.frames(), ensure_ascii=False, indent=2),encoding="utf-8")
        video.replace(out/video.name)
        manifest.replace(out/manifest.name)
    return out/(kind+".mp4")
