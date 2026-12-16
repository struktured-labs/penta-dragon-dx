
import sys, re; sys.path.insert(0,"scripts/probes/perf_vblank")
from dis import dis
rom=open(sys.argv[1] if len(sys.argv)>1 else "tmp/i52/base46/candidate.gb","rb").read()
LIVE={"H","L"}
def regs(x):
    out=set()
    for p in ("BC","DE","HL","SP","AF"):
        if p in x:
            if p!="SP" and p!="AF": out|=set(p)
            x=x.replace(p,"")
    for c in "BCDEHL":
        if re.search(r'(?<![A-Z$0-9])'+c+r'(?![A-Z0-9])',x): out.add(c)
    return out
def rw(s):
    parts=s.split(" ",1); op=parts[0]; args=parts[1] if len(parts)>1 else ""
    r=set(); w=set()
    if op=="LD":
        dst,src=args.split(",",1)
        r|=regs(src)
        if dst.startswith("("):
            r|=regs(dst)
            if "HL+" in dst or "HL-" in dst: w|={"H","L"}
        elif dst=="HL" and src.startswith("SP+"): w|={"H","L"}
        else: w|=regs(dst)
        if "HL+" in src or "HL-" in src: w|={"H","L"}
    elif op=="POP": w|=regs(args)
    elif op=="PUSH": pass
    elif op in("INC","DEC"): r|=regs(args); w|=(regs(args) if not args.startswith("(") else set())
    elif op=="ADD" and args.startswith("HL,"): r|=regs(args); w|={"H","L"}
    elif op=="ADD" and args.startswith("SP"): pass
    elif op in("ADD","ADC","SUB","SBC","AND","XOR","OR","CP"): r|=regs(args.replace("A,","",1))
    elif op in("RLC","RRC","RL","RR","SLA","SRA","SWAP","SRL","BIT","RES","SET"):
        t=args.split(",")[-1]; r|=regs(t)
        if op!="BIT" and not t.startswith("("): w|=regs(t)
    elif op=="JP" and "HL" in args: r|={"H","L"}
    return r,w
seen=set(); hits=[]
def walk(bank,a,live,depth,path):
    key=(bank,a,frozenset(live))
    if key in seen or depth>80 or not live: return
    seen.add(key); local=set(); lastA=bank
    while True:
        if a in local or a>=0x8000: return
        local.add(a)
        s,l=dis(rom,bank,a)
        if s.startswith("??"): return
        r,w=rw(s)
        bad=r&live
        if bad: hits.append((f"{bank:02X}:{a:04X} {s}",sorted(bad),path[-4:])); live=live-bad
        live=live-w
        if not live: return
        op=s.split(" ")[0]
        if s.startswith("LD A,$"): lastA=int(s[6:],16)
        if s=="CALL $0061": bank=lastA; a+=l; continue
        def tgt(): return int(s.split("$")[-1],16)
        if op=="CALL":
            t=tgt()
            if t==0x0847: walk(0x19,0x6C80,live,depth+1,path+[f"{bank:02X}:{a:04X}->19:6C80"])
            elif t>=0x8000: hits.append(("HRAM/RAM call",f"{bank:02X}:{a:04X} {s}",path[-3:]))
            elif t!=0x09BE: walk(bank,t,live,depth+1,path+[f"{bank:02X}:{a:04X}->{t:04X}"])
            a+=l; continue
        if op=="RST": hits.append(("RST",f"{bank:02X}:{a:04X} {s}")); a+=l; continue
        if op in("JP","JR"):
            if "HL" in s: return
            t=tgt()
            if t>=0x8000: hits.append(("RAM jump",f"{bank:02X}:{a:04X} {s}")); return
            if "," in s:
                if t not in (0x0061,0x09BE): walk(bank,t,live,depth+1,path+[f"{bank:02X}:{a:04X}->{t:04X}"])
                a+=l; continue
            if t in (0x0061,0x09BE): return
            a=t; continue
        if s in ("RET","RETI"): return
        a+=l
# ISR after 06DB: 0824 -> 73FC -> 7464 -> (6F1D | 76EE paths)
walk(0,0x06DC,set(LIVE),0,["06DC"])
seenh=set(); out=[]
for h in hits:
    k=str(h)
    if k not in seenh: seenh.add(k); out.append(h)
for h in out[:40]: print(h)
print("nhits",len(out))
