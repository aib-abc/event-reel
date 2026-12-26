"""Validate only explicitly reviewed, local, attributable evidence. No network or DOM editing."""
import hashlib
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

from PIL import Image, ImageStat

EAST = timezone(timedelta(hours=8))
NETWORKS = {"x": ("x.com", "twitter.com"), "bilibili": ("bilibili.com", "hdslb.com")}
MODES = {"x": {"x"}, "bilibili": {"bilibili"}, "both": set(NETWORKS)}
FORMATS = {".jpg":"JPEG", ".jpeg":"JPEG", ".png":"PNG", ".webp":"WEBP"}
INVALID = re.compile(r"^(?:待补(?:图|充)?|示意(?:图)?|无图|未填写|暂无|截图待补|待定|待截图|[.。…?？]+|TBD|TODO|N/?A)$|占位(?:图|符)?|placeholder|lorem ipsum|截图加载中|插图仅供示意", re.I)
BAD_FILE = re.compile(r"(?:^|[-_.])(?:placeholder|dummy|mock(?:up)?|blank|wireframe|skeleton|spacer|sample|example|missing|todo)(?:[-_.]|$)|占位|示意图|空白图|待补图", re.I)

def require(condition, msg):
    if not condition:
        raise ValueError(msg)

def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1048576), b""):
            h.update(chunk)
    return h.hexdigest()

def field(o, k, loc, limit=500):
    v = o.get(k)
    require(isinstance(v,str) and v.strip(), f"{loc} 缺少 {k}")
    v = v.strip()
    require(len(v)<=limit and not INVALID.search(v) and not any(ord(c)<32 and c not in "\r\n\t" for c in v),
            f"{loc} 的 {k} 超长、含控制字符或含占位内容")
    return v

def clock(s):
    t = datetime.fromisoformat(s.replace("Z","+00:00"))
    require(t.tzinfo is not None, "日期时间必须带时区")
    return t.astimezone(EAST).isoformat(timespec="seconds")

def public_url(s, platform=None):
    u = urlsplit(s)
    h = (u.hostname or "").lower()
    require(u.scheme=="https" and not (u.username or u.password or "\\" in s or any(c.isspace() for c in s))
            and u.port in (None,443) and re.fullmatch(r"[a-z0-9-]+(?:\.[a-z0-9-]+)+",h)
            and not re.search(r"(?:^|\.)(?:example\.(?:com|org|net)|local|invalid|test|example|localhost|internal)$",h)
            and not h.rsplit(".",1)[-1].isdigit(),"需要无凭据的正式 HTTPS 链接")
    require(not re.search(r"[?&](?:auth|key|token|sig|access_token|session|sessionid|signature|sid|w_rid|x-amz-signature)=",s,re.I),
            "请移除临时签名或登录参数，改用公开永久链接")
    if platform:
        require(any(h==d or h.endswith("."+d) for d in NETWORKS[platform]),f"来源域名与 {platform} 不符")
        require(u.path.strip("/"), "使用原帖或指定页面链接，不能只写首页")
        if platform=="x":
            require(re.search(r"/status(?:es)?/[0-9]+(?:/|$)",u.path),"X 需要具体原帖的 /status/ 链接")
    return s

def check_picture(path):
    require(path.is_file(),f"找不到截图 {path.name}")
    require(not BAD_FILE.search(path.name), f"文件名疑似示意图 {path.name}")
    with Image.open(path) as im:
        require(FORMATS.get(path.suffix.lower())==im.format, f"{path.name} 后缀与图像格式不符")
        require(getattr(im,"n_frames",1)==1, "需要单张静态截图")
        w,h=im.size
        require(w>=160 and h>=48 and w*h>=25000 and w*h<50000000, f"{path.name} 像素过少或过多，请重新截取正文")
        require(im.getexif().get(274,1)==1 and 34853 not in im.getexif(), "请用无定位或旋转元数据的截图")
        rgba=im.convert("RGBA")
        white=Image.new("RGB",im.size,"white")
        white.paste(rgba,mask=rgba.getchannel("A"))
        gray=white.convert("L")
        hist=gray.histogram()
        require(ImageStat.Stat(gray).stddev[0]>4 and max(hist)<.998*w*h,
                f"{path.name} 疑似空白、透明或纯色截图，请复核")
    return w,h,digest(path)

def validate(source, mode=None):
    path=Path(source).resolve()
    root=path.parent
    obj=json.loads(path.read_text(encoding="utf-8-sig"))
    require(isinstance(obj,dict),"case.json 顶层应为对象")
    selected=obj.get("platforms")
    require(isinstance(selected,list) and selected and all(p in NETWORKS for p in selected)
            and len(set(selected))==len(selected), "platforms 只能选 x、bilibili 或这两项")
    if mode:
        require(set(selected)==MODES[mode], "指定的平台与清单不一致，先按用户范围重新选材")
    data={k:field(obj,k,"专题",n) for k,n in [("title",36),("subtitle",36),("summary",480)]}
    data["platforms"]=selected
    check=data["checkedAt"]=clock(field(obj,"checkedAt","专题"))
    if obj.get("shareUrl"):
        data["shareUrl"]=public_url(field(obj,"shareUrl","专题",1800))
    rows=obj.get("timeline")
    require(isinstance(rows,list) and rows, "没有带截图的时间节点")
    ids=set()
    hashes=set()
    all_platforms=set()
    timeline=[]
    for i,item in enumerate(rows):
        loc=f"节点 {i+1}"
        require(isinstance(item,dict),f"{loc} 格式错误")
        row={k:field(item,k,loc,n) for k,n in [("id",64),("title",96),("summary",1500),("short",36)]}
        ident=row["id"]
        require(re.fullmatch(r"[A-Za-z0-9_-]+",ident) and ident not in ids, f"{loc} id 无效或重复")
        ids.add(ident)
        if "feature" in item:
            require(isinstance(item["feature"],bool), "feature 需填 true 或 false")
            row["feature"]=item["feature"]
        row["at"]=clock(field(item,"at",loc))
        require(row["at"]<=check,f"{ident} 时间晚于核对时间")
        row["timeKind"]=field(item,"timeKind",loc)
        require(row["timeKind"] in ("published","edited","checked"),"timeKind 应为 published、edited 或 checked")
        shots=item.get("shots")
        require(isinstance(shots,list) and shots, f"{ident} 缺少原帖截图")
        row["shots"]=[]
        for j,t in enumerate(shots):
            loc=f"{ident} 第 {j+1} 张"
            require(isinstance(t,dict) and t.get("reviewed") is True, f"{loc} 未逐张人工或视觉复核")
            p=field(t,"platform",loc)
            require(p in selected, f"{loc} 超出平台范围")
            url=public_url(field(t,"url",loc,2048),p)
            rel=field(t,"file",loc,180)
            require(re.fullmatch(r"evidence/[A-Za-z0-9_-][A-Za-z0-9_.-]*\.(?:jpe?g|png|webp)",rel,re.I),
                    f"{loc} 请输入 evidence/ 下的英文或数字短文件名，勿用子目录")
            f=root/rel
            require(f.resolve().parent==root/"evidence" and not f.is_symlink(),f"{loc} 需要本项目的真实文件")
            w,h,sha=check_picture(f)
            require(sha not in hashes, f"{loc} 重复使用同一张截图，请合并同一进展或补对应原图")
            if "sha256" in t:
                require(sha==t["sha256"],f"{loc} 自上次核对后已变更，请重新核实")
            hashes.add(sha)
            kind=field(t,"kind",loc)
            require(kind in ("page","archive","user"),f"{loc} 缺少截图类型")
            captured=clock(field(t,"capturedAt",loc))
            require(captured<=check, f"{loc} 采集时间晚于核对时间")
            posted=clock(field(t,"postedAt",loc)) if t.get("postedAt") else None
            if posted:
                require(posted<=captured, f"{loc} 截图早于原帖发布时间，请检查时区")
            elif len(shots)==1 and kind=="page" and row["timeKind"]=="published":
                require(captured>=row["at"], f"{loc} 截图早于发帖时间，请检查时区")
            all_platforms.add(p)
            row["shots"].append(dict(file=rel,platform=p,caption=field(t,"caption",loc,90),url=url,kind=kind,
                                      capturedAt=captured,reviewed=True,width=w,height=h,sha256=sha))
            if posted:
                row["shots"][-1]["postedAt"]=posted
        timeline.append(row)
    require(all_platforms==set(selected), "每个指定平台都必须有已核对的真实截图")
    data["timeline"]=sorted(timeline,key=lambda t:t["at"])
    questions=obj.get("questions",[])
    require(isinstance(questions,list),"questions 应为列表")
    data["questions"]=[]
    for q in questions:
        require(isinstance(q,dict) and q.get("id") in ids,"焦点问题必须指向有截图的节点")
        data["questions"].append({"q":field(q,"q","焦点问题",100),"a":field(q,"a","焦点问题",600),"id":q["id"]})
    return data

def pictures(data):
    return [s for row in data["timeline"] for s in row["shots"]]
