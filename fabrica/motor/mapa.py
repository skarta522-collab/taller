import sys
from PIL import Image, ImageDraw
src,out,ox,oy,mx,my=sys.argv[1],sys.argv[2],*map(int,sys.argv[3:7])
W,H=840,700
im=Image.open(src).convert('RGB'); c=im.crop((ox,oy,ox+W,oy+H)); d=ImageDraw.Draw(c)
x,y=mx-ox,my-oy
for r,w,col in [(52,12,(0,0,0)),(52,7,(255,40,40))]: d.ellipse((x-r,y-r,x+r,y+r),outline=col,width=w)
d.polygon([(x,y+6),(x-16,y-28),(x+16,y-28)],fill=(255,40,40),outline=(0,0,0))
d.ellipse((x-20,y-58,x+20,y-18),fill=(255,40,40),outline=(0,0,0),width=3)
d.ellipse((x-7,y-45,x+7,y-31),fill=(255,255,255))
o=Image.new('RGB',(W+16,H+16),(119,255,0)); o.paste(c,(8,8)); o.save(out)
