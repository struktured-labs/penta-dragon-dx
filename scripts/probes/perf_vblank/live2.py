
import sys; sys.path.insert(0,"scripts/probes/perf_vblank")
from dis import dis
import re
rom=open("tmp/i52/base46/candidate.gb","rb").read()
def rd(bank,a): return rom[a if a<0x4000 else bank*0x4000+a-0x4000]
def regs_rw(s):
    # returns (reads,writes) sets among B,C,D,E for instruction text s
    m=s.split(" ",1); op=m[0]; args=m[1] if len(m)>1 else ""
    r=set(); w=set()
    def regs_in(x):
        out=set()
        x=x.replace("(HL)","").replace("(HL+)","").replace("(HL-)","")
        for p,rs in (("BC","BC"),("DE","DE")):
            if p in x: out|=set(rs); x=x.replace(p,"")
        for c in "BCDE":
            if re.search(r'\b'+c+r'\b',x): out.add(c)
        return out
    if op in("LD",):
        dst,src=args.split(",",1)
        r|=regs_in(src)
        if dst.startswith("("): r|=regs_in(dst)
        else: w|=regs_in(dst)
    elif op=="POP": w|=regs_in(args)
    elif op=="PUSH": pass  # saved, not a semantic read
    elif op in("INC","DEC"): r|=regs_in(args); w|=regs_in(args)
    elif op in ("ADD","ADC","SUB","SBC","AND","XOR","OR","CP"):
        r|=regs_in(args.replace("A,","",1) if args.startswith("A,") else args)
        if args.startswith("HL,"): r|=regs_in(args[3:])
    elif op in ("RLC","RRC","RL","RR","SLA","SRA","SWAP","SRL","BIT","RES","SET"):
        r|=regs_in(args.split(",")[-1])
        if op in("RES","SET") or op not in ("BIT",): w|=regs_in(args.split(",")[-1])
    return r,w
seen=set(); hits=[]
def walk(bank,a,live,depth,path):
    key=(bank,a,frozenset(live))
    if key in seen or depth>60 or not live: return
    seen.add(key)
    local=set(); lastA=bank
    while True:
        if a in local: return
        local.add(a)
        b=0 if a<0x4000 else bank
        s,l=dis(rom,bank,a)
        if s.startswith("??"): hits.append(("??",hex(bank),hex(a))); return
        r,w=regs_rw(s)
        bad=r&live
        if bad: hits.append((f"{bank:02X}:{a:04X} {s}",sorted(bad),path[-3:])); live=live-bad
        live=live-w
        if not live: return
        op=s.split(" ")[0]
        if s.startswith("LD A,$"): lastA=int(s[6:],16)
        if s=="CALL $0061":
            bank=lastA; a+=l; continue
        def tgt(): return int(s.split("$")[-1],16)
        if op=="CALL":
            t=tgt()
            if t==0x0847: walk(0x19,0x6C80,live,depth+1,path+[f"{a:04X}->19:6C80"])
            elif t in (0x09BE,): pass
            else: walk(bank,t,live,depth+1,path+[f"{a:04X}->{t:04X}"])
            a+=l; continue
        if op=="JP" and "HL" in s: hits.append(("JP HL",f"{bank:02X}:{a:04X}")); return
        if op in("JP","JR"):
            t=tgt()
            if "," in s:
                if t not in (0x0061,0x09BE): walk(bank,t,live,depth+1,path+[f"{a:04X}->{t:04X}"])
                a+=l; continue
            if t in (0x0061,0x09BE): return
            a=t; continue
        if op in("RET","RETI"):
            if s in("RET","RETI"): return
            a+=l; continue
        if op=="RST": hits.append(("RST",f"{bank:02X}:{a:04X}",s)); a+=l; continue
        a+=l
print("rom bytes 0058:", rom[0x58:0x60].hex(), "09BE:", rom[0x9be:0x9d0].hex())
for start in (0x6F1D,0x7703):
    walk(13,start,{"B","D","E"},0,[f"start {start:04X}"])
walk(0x19,0x6C80,{"B","D","E"},0,["helper"])
for h in hits[:40]: print(h)
print("nhits",len(hits))
