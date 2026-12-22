import json,sys,subprocess,re,os,difflib,unicodedata
S=json.load(open(sys.argv[1])); out=sys.argv[2]; tag=S["key"]
def dur(f): return float(subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",f]))
vo=S["vo"]; WH=json.load(open(S["words"])); script=S["text"].split(); vodur=dur(vo)
def norm(w):
    w=unicodedata.normalize("NFD",w.lower()); w="".join(c for c in w if unicodedata.category(c)!="Mn"); return re.sub(r"[^a-z0-9]","",w)
sm=difflib.SequenceMatcher(None,[norm(x) for x in script],[norm(w[0]) for w in WH],autojunk=False)
T=[None]*len(script)
for a,b,size in sm.get_matching_blocks():
    for k in range(size): T[a+k]=[WH[b+k][1],WH[b+k][2]]
i=0
while i<len(T):
    if T[i] is None:
        j=i
        while j<len(T) and T[j] is None: j+=1
        t0=T[i-1][1] if i>0 else 0.0; t1=T[j][0] if j<len(T) else vodur
        st=(t1-t0)/(j-i)
        for k in range(j-i): T[i+k]=[t0+k*st,t0+(k+1)*st]
        i=j
    else: i+=1
off=0.4; main=vodur+off+0.4; END=S.get("end_dur",4.5); total=main+END
os.makedirs(f"cuts_{tag}",exist_ok=True); lst=open(f"cuts_{tag}/list.txt","w")
acc=0; segs=[]
for src,s0,d in S["clips"]:
    if acc>=main: break
    d=min(d,main-acc) if acc+d>main else d; segs.append((src,s0,d)); acc+=d
segs.append((S["end_bg"][0],S["end_bg"][1],END))
for i,(src,s0,d) in enumerate(segs):
    fn=f"cuts_{tag}/c{i}.mp4"
    subprocess.run(["ffmpeg","-nostdin","-v","error","-y","-ss",str(s0),"-t",f"{d:.3f}","-i",src,"-vf",("eq=gamma=%s:brightness=0.03,"%S["gamma"] if S.get("gamma") else "")+"fps=30,scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720,setsar=1","-af","aresample=44100,afade=t=in:d=0.05,afade=t=out:st=%.2f:d=0.06"%(d-0.06),"-ac","2","-c:v","libx264","-preset","veryfast","-crf","18","-c:a","aac","-b:a","192k",fn],check=True)
    lst.write(f"file 'c{i}.mp4'\n")
lst.close()
seq=f"cuts_{tag}/seq.mp4"
subprocess.run(["ffmpeg","-nostdin","-v","error","-y","-f","concat","-safe","0","-i",f"cuts_{tag}/list.txt","-c","copy",seq],check=True)
mv=S.get("music_vol",0.14)
# 17-dic: a veces el sonido del tráiler (explosiones, diálogos) va de fondo en vez de la música; igual se agacha cuando habla la voz.
TRAILER=S.get("sonido")=="trailer"
if TRAILER: S["bed"]=max(S.get("bed",0.2),0.6); mv=mv*0.35
# Voz clara (pedido del dueño 17-dic: "la voz casi no se escucha"): la voz sube y la música + sonido del juego
# se agachan automáticamente mientras ella habla (sidechain), y vuelven a subir en las pausas.
# 17-dic tarde ("la voz la sentí baja a comparación de la música"): voz 2.2, la música se agacha más fuerte
# y todo el reel sale a -14 LUFS (el volumen que usan Facebook y TikTok), antes salía a -16.
fc=f"[0:a]volume={S.get('bed',0.2)}[bed];[1:a]adelay={int(off*1000)}|{int(off*1000)},apad,volume={S.get('voz_vol',2.2)},asplit=2[vo][sc];"
fc+=f"[3:a]atrim=start={S.get('music_start',0)},asetpts=PTS-STARTPTS,volume='"+(("0.35" if TRAILER else "1") if S.get("music_flat") else f"if(gte(t,{main}),{mv}*2.4,{mv})")+"':eval=frame"+("" if S.get("music_flat") else ",afade=t=in:d=1.0")+"[mu];"
fc+="[bed][mu]amix=inputs=2:duration=first:normalize=0[fondo];[fondo][sc]sidechaincompress=threshold=0.015:ratio=14:attack=10:release=400[fondo2];"
fc+=f"[fondo2][vo]amix=inputs=2:duration=first:normalize=0,afade=t=out:st={total-0.9}:d=0.9,loudnorm=I=-14:TP=-1.5:LRA=9,alimiter=limit=0.95[aout];"
# 17-dic (el dueño vio "ER-MAN 2" en vez de "SPIDER-MAN 2"): el acercamiento cortaba los lados del tráiler (títulos y logos).
# Encuadre "mixto" (por defecto): alterna video COMPLETO y ACERCADO cada ~3 s, y los últimos cortes van completos
# (ahí suelen salir el título y el logo del juego). "completo" = nunca recorta; "cerca" = como antes.
modo=S.get("encuadre","mixto"); ventanas=[]
if modo=="cerca": ventanas=[(0,main)]
elif modo=="mixto":
    t=0.0; cerca=True; ult=0.0; clipsegs=segs[:-1]
    for i,(_,_,d) in enumerate(clipsegs):
        if t-ult>=3.0: cerca=not cerca; ult=t
        if cerca and i<len(clipsegs)-2: ventanas.append((t,min(t+d,main)))
        t+=d
zoom="+".join(f"between(t,{a:.2f},{b-0.01:.2f})" for a,b in ventanas) or "0"
# 18-dic (medidor: la gente se queda 2,5 a 4,5 s y se va): los primeros segundos llenan TODA la pantalla,
# sin franjas borrosas, para que el arranque se vea como un video nativo y no como un tráiler pegado.
LLENO=min(S.get("lleno",3.2),main)
fc+="[0:v]split=4[s1][s2][s3][s4];[s1]scale=720:1280:force_original_aspect_ratio=increase,crop=720:1280,boxblur=26:2,eq=brightness=-0.3[bg];"
fc+="[s2]scale=720:-2[fgw];[s3]scale=-2:760,crop=720:760[fgz];[s4]scale=720:1280:force_original_aspect_ratio=increase,crop=720:1280[full];"
fc+=f"[bg][fgw]overlay=0:630-h/2:enable='lt(t,{main})'[c0];[c0][fgz]overlay=0:250:enable='{zoom}'[c0b];[c0b][full]overlay=0:0:enable='lt(t,{LLENO:.2f})',vignette=PI/5[c1];"
fc+=f"[2:v]scale={S.get('logo_w',520)}:-1[lg];[c1][lg]overlay=(W-w)/2:330:enable='gte(t,{main})'[c3];"
last="c3"
if S.get("blackout"):
    a,b=S["blackout"]; fc+=f"[{last}]drawbox=x=0:y=0:w=iw:h=ih:color=black@0.92:t=fill:enable='between(t,{a},{b})'[cb];"; last="cb"
for k,ins in enumerate(S.get("inserts",[])):
    fc+=f"[{4+k}:v]scale={ins.get('w',680)}:-1,format=rgba,fade=t=in:st={ins['start']}:d=0.15:alpha=1[in{k}];[{last}][in{k}]overlay=(W-w)/2:{ins.get('y',300)}:enable='between(t,{ins['start']},{ins['end']})'[ci{k}];"; last=f"ci{k}"
fc+=f"[{last}]ass=subs_{tag}.ass[vout]"
def ts(t): return f"{int(t//3600)}:{int(t%3600//60):02d}:{t%60:05.2f}"
G="&H0077FF00&"; W="&H00FFFFFF&"
L=["[Script Info]","ScriptType: v4.00+","PlayResX: 720","PlayResY: 1280","","[V4+ Styles]",
"Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
"Style: S,Montserrat ExtraBold,60,&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,1,0,0,0,100,100,0,0,1,7,4,5,20,20,0,1",
"Style: B,Montserrat ExtraBold,30,&H00000000,&H00000000,&H0077FF00,&H0077FF00,1,0,0,0,100,100,0,0,3,12,0,5,20,20,0,1",
"Style: VP,Montserrat ExtraBold,40,&H00FFFFFF,&H00FFFFFF,&H00F27718,&H00F27718,1,0,0,0,100,100,0,0,3,22,0,5,20,20,0,1",
"Style: WA,Montserrat ExtraBold,38,&H00FFFFFF,&H00FFFFFF,&H0066D325,&H0066D325,1,0,0,0,100,100,0,0,3,22,0,5,20,20,0,1","","[Events]","Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
def ev(a,b,txt,layer=1,st="S"): L.append(f"Dialogue: {layer},{ts(a)},{ts(b)},{st},,0,0,0,,{txt}")
ev(0,main,r"{\pos(360,110)\fad(200,0)}"+S["series"],2,"B")
ev(0,main,r"{\pos(360,180)\fs46\fad(200,0)}"+S["title"])
if S.get("portada"):  # 18-dic (su pedido): cartel grande en el primer segundo, p. ej. "TRUCO PARA GTA 6", para enganchar
    # 22-dic (el dueño: ningún reel igual a otro): el cartel se mantiene, pero cambia color, lugar, tamaño y entrada en cada reel
    import zlib as _z
    _n=_z.crc32(S.get("key","").encode())
    _caja=["&H0077FF00","&H0000D7FF","&H00FF8C1E","&H003C14DC","&H00FFFFFF","&H00B400FF","&H0000A5FF"][_n%7]   # verde, amarillo, azul, rojo, blanco, morado, naranja
    _letra="&H00FFFFFF" if _caja in ("&H003C14DC","&H00FF8C1E","&H00B400FF") else "&H00000000"
    _y=[600,470,760,540,690][(_n//7)%5]; _fs=[78,70,88,74][(_n//35)%4]; _rot=["","\\frz-4","\\frz3",""][(_n//140)%4]
    _ent=[r"\fscx70\fscy70\t(0,160,\fscx108\fscy108)\t(160,300,\fscx100\fscy100)", r"\move(-200,%d,360,%d,0,220)"%(_y,_y), r"\move(920,%d,360,%d,0,220)"%(_y,_y), r"\fad(220,0)\fscx130\fscy130\t(0,260,\fscx100\fscy100)"][(_n//560)%4]
    _pos="" if "\\move" in _ent else r"\pos(360,%d)"%_y
    ev(0,1.9,"{"+_pos+r"\fs"+str(_fs)+r"\1c"+_letra+r"\3c"+_caja+r"\4c"+_caja+_rot+_ent+r"\fad(0,250)}"+S["portada"],4,"B")
for c in S.get("cards",[]): ev(c[1],c[2],r"{\pos(360,"+str(c[3] if len(c)>3 else 820)+r")\fs34\fad(120,80)}"+c[0],3,"B")
ws=[[script[k].upper(),T[k][0]+off,T[k][1]+off] for k in range(len(script))]
groups=[];cur=[]
for x in ws:
    cur.append(x)
    if len(cur)>=3 or re.search(r"[.,?!:¿؟،]$",x[0]) or len(" ".join(y[0] for y in cur))>16: groups.append(cur);cur=[]
if cur: groups.append(cur)
for gi,g in enumerate(groups):
    nxt=groups[gi+1][0][1] if gi+1<len(groups) else main
    if S.get("rtl"):  # 19-dic: árabe: los cambios de color palabra por palabra desordenan la frase (libass), así que va la frase entera sin marcas
        txt=" ".join(y[0] for y in g); fs=80 if len(txt)<=14 else 68
        ev(g[0][1],min(g[-1][2]+0.4,nxt),r"{\pos(360,915)\fs"+str(fs)+"}"+txt); continue
    for i,x in enumerate(g):
        a=x[1]; b=g[i+1][1] if i+1<len(g) else min(x[2]+0.4,nxt)
        txt=" ".join((r"{\c"+G+r"\fscx115\fscy115}"+y[0]+r"{\c"+W+r"\fscx100\fscy100}") if j==i else y[0] for j,y in enumerate(g))
        fs=80 if len(" ".join(y[0] for y in g))<=14 else 68
        # 17-dic: más grandes y más arriba (en 1120 los tapaban el texto y los botones de Facebook/TikTok)
        ev(a,b,r"{\pos(360,915)\fs"+str(fs)+"}"+txt)  # 19-dic: zona segura (YouTube tapa el 20-25 % de abajo y la franja derecha)
e=list(S["end"])+["","","","",""]
wa="WHATSAPP" in e[2]  # cierre con WhatsApp: botón verde de WhatsApp con el número
ev(main,total,r"{\pos(360,240)\fs50\c"+G+r"\fad(200,0)}"+e[0])
ev(main+0.3,total,r"{\pos(360,720)\fs44\fad(200,0)}"+e[1])
if wa and e[3]:
    ev(main+0.6,total,r"{\pos(360,850)\fad(200,0)}"+e[2]+r"\N{\fs60}"+e[3],2,"WA")
elif e[2].startswith("VER P"):  # botón azul "Ver página" (Kratox)
    ev(main+0.6,total,r"{\pos(360,850)\fad(200,0)}"+e[2],2,"VP")
else:
    ev(main+0.6,total,r"{\pos(360,820)\fad(200,0)\fs36}"+e[2],2,"WA" if wa else "B")
    if e[3]: ev(main+0.9,total,r"{\pos(360,900)\fs64\c"+G+r"\fad(200,0)}"+e[3])
if e[4]: ev(main+1.2,total,r"{\pos(360,960)\fs30\fad(200,0)}"+e[4])
open(f"subs_{tag}.ass","w").write("\n".join(L)+"\n")
subprocess.run(["ffmpeg","-nostdin","-v","error","-y","-i",seq,"-i",vo,"-loop","1","-i",S["logo"],"-stream_loop","-1","-i",S["music"],*sum([["-loop","1","-i",x["img"]] for x in S.get("inserts",[])],[]),"-filter_complex",fc,"-map","[vout]","-map","[aout]","-t",f"{total:.2f}","-c:v","libx264","-preset","veryfast","-b:v","2400k","-maxrate","2800k","-bufsize","5000k","-pix_fmt","yuv420p","-c:a","aac","-b:a","128k","-movflags","+faststart",out],check=True)
print("OK",out,round(total,1))
