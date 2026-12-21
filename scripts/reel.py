#!/usr/bin/env python3
"""本地审片、检查切点或按帧剪一条同规格试片。只依赖 ffmpeg、ffprobe 和 Python 3.9+。"""
import argparse
from fractions import Fraction
import json
from pathlib import Path
import shutil
import subprocess
import sys

def run(args, capture=False):
    return subprocess.run([str(i) for i in args], stdout=subprocess.PIPE if capture else None,
                          check=True, text=True).stdout

def probe(file):
    p = Path(file).resolve(strict=True)
    if not p.is_file():
        raise ValueError(f"需要本地媒体文件 {p}")
    info = json.loads(run(["ffprobe", "-v", "error", "-protocol_whitelist", "file",
                          "-count_frames", "-show_streams", "-of", "json", p], True))
    video = next((s for s in info['streams'] if s['codec_type']=='video' and
                  not s.get('disposition',{}).get('attached_pic')), None)
    audio = next((s for s in info['streams'] if s['codec_type']=='audio'), None)
    if not video or not video.get('nb_read_frames','').isdigit():
        raise ValueError(f"没有可解码的视频帧 {p}")
    return p, video, audio

def stream_summary(stream):
    if stream is None:
        return None
    return {k:stream.get(k) for k in ("index","codec_name","width","height","sample_aspect_ratio",
            "color_space","color_transfer","sample_rate","channels","avg_frame_rate",
            "r_frame_rate","nb_read_frames","duration","start_time") if k in stream}

def ff():
    return ["ffmpeg","-nostdin","-hide_banner","-v","error","-xerror","-n"]

def review(args):
    p,v,a = probe(args.source)
    count = int(v["nb_read_frames"])
    lo,hi = args.start, args.stop if args.stop is not None else count
    if not 0<=lo<hi<=count or not 1<=args.samples<=64:
        raise ValueError(f"有效区间 [0,{count})，抽样数 1 至 64")
    n=min(args.samples,hi-lo)
    indices=[lo+round(i*(hi-lo-1)/max(1,n-1)) for i in range(n)]
    out=Path(args.folder).resolve()
    out.mkdir(parents=True,exist_ok=False)
    info={"source":str(p),"video":stream_summary(v),"audio":stream_summary(a),
          "frame_range":[lo,hi],"sheet_indices":indices}
    cols=min(4,n)
    expr = '+'.join(f'eq(n,{i})' for i in indices)
    args_ff = ff()+["-protocol_whitelist","file","-i",p]
    for name,selector in [('first',f'eq(n,{lo})'),('last',f'eq(n,{hi-1})'),('sheet',expr)]:
        graph=f"select='{selector}'"
        if name=="sheet":
            graph+=f",scale=300:-2,tile={cols}x{(n+cols-1)//cols}:padding=2"
        args_ff+=["-map",f"0:{v['index']}","-vf",graph,"-frames:v","1",out/(name+".png")]
    run(args_ff)
    if not all((out/(k+".png")).stat().st_size for k in ['first','last','sheet']):
        raise ValueError("未取得完整检查图")
    report=json.dumps(info,ensure_ascii=False,indent=2)
    (out/"review.json").write_text(report+"\n",encoding="utf-8")
    print(report)

def seam(args):
    p,v,a = probe(args.source)
    rate=Fraction(v['avg_frame_rate'])
    if rate<=0 or rate!=Fraction(v['r_frame_rate']):
        raise ValueError('切点工具需要恒定帧率，请先在副本上规范化')
    if a and abs(float(a.get('start_time',0))-float(v.get('start_time',0)))>1/float(rate):
        raise ValueError('音视频起点不一致，请先校正副本')
    at=args.frame if args.frame is not None else round(Fraction(args.at)*rate)
    count=int(v['nb_read_frames'])
    if not 0<at<count or not 1<=args.radius<=8 or not 0<args.context<=30:
        raise ValueError(f'切点帧应在 1 到 {count-1}，每侧 1 到 8 帧，上下文每侧大于 0 且不超过 30 秒')
    n=max(args.radius,round(args.context*rate))
    lo,hi=max(0,at-n),min(count,at+n)
    radius=min(args.radius,at,count-at)
    out=Path(args.folder).resolve()
    out.mkdir(parents=True,exist_ok=False)
    cmd=ff()+['-protocol_whitelist','file','-i',p]
    stream=f"0:{v['index']}"
    for name,start in [('before',at-radius),('after',at)]:
        graph=(f'trim=start_frame={start}:end_frame={start+radius},'
               f'scale=300:-2,tile={radius}x1:padding=2')
        cmd+=['-map',stream,'-vf',graph,'-frames:v','1',out/(name+'.png')]
    cmd+=['-map',stream,'-vf',f'trim=start_frame={lo}:end_frame={hi},setpts=PTS-STARTPTS',
          '-c:v','libx264','-pix_fmt','yuv420p','-crf','15','-preset','fast']
    if a:
        cmd+=['-map',f"0:{a['index']}",'-af',
              f'asetpts=PTS-STARTPTS,atrim=start={float(lo/rate)}:end={float(hi/rate)},asetpts=PTS-STARTPTS',
              '-c:a','aac','-b:a','192k']
    run(cmd+[out/'context.mp4'])
    _,vc,ac=probe(out/'context.mp4')
    if int(vc['nb_read_frames'])!=hi-lo or not all((out/f).stat().st_size for f in ['before.png','after.png']):
        raise ValueError('切点预览不完整，请查源文件时间戳')
    info={'source':str(p),'video':stream_summary(v),'audio':stream_summary(a),
          'boundary_frame':at,'boundary_seconds':float(at/rate),
          'before_indices':list(range(at-radius,at)),'after_indices':list(range(at,at+radius)),
          'context_range':[lo,hi],'boundary_in_context_frame':at-lo,'context_audio':stream_summary(ac)}
    if a and not ac:
        info['warning']='该区间未取得音频，请检查原片音轨是否已结束'
    report=json.dumps(info,ensure_ascii=False,indent=2)
    (out/'seam.json').write_text(report+'\n',encoding='utf-8')
    print(report)

def cut(args):
    plan=Path(args.plan).resolve(strict=True)
    parts=json.loads(plan.read_text(encoding="utf-8"))
    if not isinstance(parts,list) or not parts:
        raise ValueError("镜头清单需要非空数组")
    out=Path(args.output).resolve()
    if out.suffix.lower()!='.mp4' or out.exists():
        raise ValueError("请使用新的 .mp4 文件名")
    command=ff()
    filters=[]; links=[]; spec=None; frames=0
    for i,item in enumerate(parts):
        p,v,a=probe(plan.parent/item["file"])
        rate=Fraction(v["avg_frame_rate"])
        sz=(v["width"],v["height"],rate)
        if spec is None: spec=sz
        rotation=any(x.get("rotation",0) for x in v.get("side_data_list",[]))
        if (sz!=spec or rate<=0 or rate!=Fraction(v["r_frame_rate"]) or rotation
            or v.get('sample_aspect_ratio','1:1') not in ('1:1','N/A') or v.get('color_transfer') in ('smpte2084','arib-std-b67')):
            raise ValueError(f"先统一为同尺寸同恒定帧率的正向 SDR 方像素素材 {p}")
        lo,hi=item["in"],item["out"]
        if type(lo)!=int or type(hi)!=int or not 0<=lo<hi<=int(v['nb_read_frames']):
            raise ValueError(f"镜头 {i+1} 入出帧越界或类型不对")
        if a and abs(float(a.get('start_time',0))-float(v.get('start_time',0)))>1/float(rate):
            raise ValueError(f"先校正音画起点 {p}")
        frames+=hi-lo
        command+=["-protocol_whitelist","file","-i",p]
        filters.append(f"[{i}:{v['index']}]trim=start_frame={lo}:end_frame={hi},setpts=PTS-STARTPTS,format=yuv420p,setsar=1[v{i}]")
        seconds=float((hi-lo)/rate)
        sound=(f"[{i}:{a['index']}]asetpts=PTS-STARTPTS,atrim=start={float(lo/rate)}:end={float(hi/rate)},asetpts=PTS-STARTPTS,"
               "aresample=48000,aformat=channel_layouts=stereo,apad" if a else "anullsrc=r=48000:cl=stereo")
        filters.append(f"{sound},atrim=duration={seconds},asetpts=PTS-STARTPTS[a{i}]")
        links.append(f"[v{i}][a{i}]")
    filters.append(''.join(links)+f"concat=n={len(parts)}:v=1:a=1[v][a]")
    run(command+["-filter_complex",";".join(filters),"-map","[v]","-map","[a]","-r",str(rate),
                 "-c:v","libx264","-crf","16","-preset","fast","-c:a","aac","-b:a","192k",
                 "-movflags","+faststart",out])
    _,vo,ao=probe(out)
    if int(vo['nb_read_frames'])!=frames or not ao or abs(float(ao['duration'])-float(frames/rate))>max(.025,1/float(rate)):
        raise ValueError("导出帧数或声音时长异常，请检查素材时间戳")
    print(f"{out}  {frames} 帧  {float(frames/rate):.3f} 秒  {rate} fps")

def main():
    cli=argparse.ArgumentParser(description=__doc__)
    commands=cli.add_subparsers(dest="command",required=True)
    r=commands.add_parser("review",help="导出所选区间的首尾帧、抽帧图和 JSON")
    r.add_argument("source");r.add_argument("folder")
    r.add_argument("--start",type=int,default=0);r.add_argument("--stop",type=int)
    r.add_argument("--samples",type=int,default=12)
    s=commands.add_parser("seam",help="按指定切点导出前后帧条、原速上下文和索引")
    s.add_argument("source");s.add_argument("folder")
    pos=s.add_mutually_exclusive_group(required=True)
    pos.add_argument("--at",help="秒数，就近取帧")
    pos.add_argument("--frame",type=int,help="后一镜首帧，零基")
    s.add_argument("--radius",type=int,default=4,help="每侧连续帧数，1 至 8")
    s.add_argument("--context",type=float,default=2,help="每侧预览秒数，最多 30")
    k=commands.add_parser("cut",help="按清单拼接同规格素材，生成一条本地试剪 MP4")
    k.add_argument("plan");k.add_argument("output")
    args=cli.parse_args()
    for tool in ("ffmpeg","ffprobe"):
        if not shutil.which(tool):cli.error(f"缺少 {tool}")
    {"review":review,"seam":seam,"cut":cut}[args.command](args)
if __name__=="__main__":
    try: main()
    except (OSError,ValueError,KeyError,TypeError,ZeroDivisionError,subprocess.CalledProcessError) as e:
        sys.exit("未完成，请检查输入或上方媒体错误。"+str(e))
