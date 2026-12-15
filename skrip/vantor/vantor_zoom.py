import json,numpy as np,rasterio,shapely
from rasterio.windows import Window
from rasterio.features import rasterize
from PIL import Image
from shapely.geometry import shape
from pyproj import Transformer
D="/data/kayu_obia/keluaran/vantor_uji"
for i,h in enumerate(json.load(open(D+"/daftar.json"))):
    t=h["tif"]; fc=json.load(open(t[:-4]+"_hasil/tumpukan_kayu.geojson"))
    with rasterio.open(t) as r:
        tr=Transformer.from_crs(4326,r.crs,always_xy=True).transform
        geo=[shapely.transform(shape(f["geometry"]),lambda c: np.column_stack(tr(c[:,0],c[:,1]))) for f in fc["features"]]
        luas=sorted(g.area for g in geo)
        if luas: print(h["pesanan"],"n",len(luas),"luas m2 median %.0f p90 %.0f maks %.0f total %.0f"%(luas[len(luas)//2],luas[int(len(luas)*.9)],luas[-1],sum(luas)), fc["features"][0]["properties"])
        x,y=tr(h["lon"],h["lat"]); row,col=r.index(x,y); n=min(900,r.width)
        w=Window(max(0,min(col-n//2,r.width-n)),max(0,min(row-n//2,r.height-n)),n,n)
        a=r.read([3,2,1],window=w).astype("f4"); lo,hi=np.percentile(a[a>0],[2,98])
        rgb=(np.clip((a-lo)/(hi-lo),0,1)**0.8*255).astype("u1").transpose(1,2,0).copy()
        polos=rgb.copy()
        if geo:
            m=rasterize([(g.boundary,1) for g in geo],out_shape=(n,n),transform=r.window_transform(w),all_touched=True); rgb[m==1]=(255,230,0)
        rr=row-int(w.row_off); cc=col-int(w.col_off)
        rgb[max(0,rr-1):rr+2,max(0,cc-25):cc+25]=(255,0,0); rgb[max(0,rr-25):rr+25,max(0,cc-1):cc+2]=(255,0,0)
        Image.fromarray(np.concatenate([polos,np.full((n,8,3),255,"u1"),rgb],1)).save(f"{D}/zoom{i}.png")
