"""Graphiques du rapport, à partir des agrégats exportés dans donnees/ (voir export_donnees.sql)."""
import pandas as pd, matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt, matplotlib.dates as md
from matplotlib.patches import Rectangle
from matplotlib.ticker import FuncFormatter
from pathlib import Path
H=Path(__file__).parent; OUT=H.parent; D=H/"donnees"
B,O,INK,MUT="#257de0","#f47230","#191919","#666666"
plt.rcParams.update({"font.family":"Times New Roman","font.size":12,"axes.edgecolor":"#bbbbbb","axes.labelcolor":MUT,
 "xtick.color":MUT,"ytick.color":MUT,"axes.spines.top":False,"axes.spines.right":False,"axes.grid":True,"grid.color":"#ececec","axes.axisbelow":True})
fr=FuncFormatter(lambda v,_:f"{v:,.0f}".replace(","," "))
MOIS={1:"janv.",2:"févr.",3:"mars"}
dt=FuncFormatter(lambda v,_:(lambda d:f"{d.day} {MOIS.get(d.month,'avr.')}")(md.num2date(v)))
b=pd.read_csv(D/"batch_horaire.csv",parse_dates=[0],index_col=0).rides
s=pd.read_csv(D/"flux_horaire.csv",parse_dates=[0],index_col=0).rides
def save(f,n): f.tight_layout(); f.savefig(OUT/n,dpi=200); plt.close(f)
# 1. demande journalière
f,a=plt.subplots(figsize=(7.4,3.3)); j=b.resample("D").sum()
a.plot(j.index,j,color=B,lw=2); a.set_ylim(0,150000); a.yaxis.set_major_formatter(fr); a.xaxis.set_major_formatter(dt); a.set_ylabel("Courses par jour")
for d,t,dy in((j.idxmin(),"min.",-14000),(j.idxmax(),"max.",5000)):
    a.plot(d,j[d],"o",color=B,ms=7,mec="white"); a.annotate(f"{t} {fr(j[d],0)}",(d,j[d]+dy),ha="center",color=INK,fontsize=11)
save(f,"g_demande_jour.png")
# 2. profil horaire
f,a=plt.subplots(figsize=(7.4,3.3)); we=b.index.day_of_week>=5
for m,c,l,h,dy in((~we,B,"Semaine",18,250),(we,O,"Week-end",3.4,1700)):
    x=b[m]; n=len(set(x.index.date)); p=x.groupby(x.index.hour).sum()/n
    a.plot(p.index,p,color=c,lw=2,label=l); a.annotate(l,(h,p[int(h)]+dy),ha="center",color=INK)
a.set_xticks(range(0,24,3)); a.set_xlabel("Heure de la journée"); a.set_ylabel("Courses par heure (moyenne)"); a.set_ylim(0,9000); a.yaxis.set_major_formatter(fr); a.legend(frameon=False,loc="lower right")
save(f,"g_profil_horaire.png")
# 3. dix premières zones
t=pd.read_csv(D/"top_zones.csv").iloc[::-1]; f,a=plt.subplots(figsize=(7.4,3.7))
a.barh(t.zone,t.rides,color=B,height=.62); a.grid(False); a.set_xticks([]); a.spines["bottom"].set_visible(False); a.tick_params(axis="y",length=0,labelcolor=INK)
for i,v in enumerate(t.rides): a.text(v+5000,i,fr(v,0),va="center",color=INK,fontsize=11)
a.set_xlim(0,520000); save(f,"g_top_zones.png")
# 4. flux et lot
f,a=plt.subplots(figsize=(7.4,3.4)); jb,js=b.resample("D").sum(),s.resample("D").sum().reindex(b.resample("D").sum().index).fillna(0)
a.fill_between(jb.index,jb,color="#d4d4d4",lw=0,label="Traitement par lots (référence)"); a.plot(js.index,js.where(js>0),color=B,lw=2,label="Traitement en flux")
a.annotate("Fenêtres absentes\n13 févr. – 2 mars",(pd.Timestamp("2024-02-22"),15000),ha="center",color=INK)
a.set_ylim(0,175000); a.yaxis.set_major_formatter(fr); a.xaxis.set_major_formatter(dt); a.set_ylabel("Courses par jour"); a.legend(frameon=False,loc="upper left",ncol=2)
save(f,"g_flux_lots.png")
# 5. maquette du tableau de bord (aucune donnée réelle)
f,a=plt.subplots(figsize=(7.4,4.7)); a.axis("off"); a.set_xlim(0,100); a.set_ylim(0,64)
def box(x,y,w,h,t="",fc="white"):
    a.add_patch(Rectangle((x,y),w,h,fc=fc,ec="#888888",lw=.9))
    if t: a.text(x+1.5,y+h-1.5,t,va="top",weight="bold",fontsize=11,color=INK)
box(0,0,100,64); box(0,58,100,6,fc="#e4e4e4"); a.text(2,61,"UrbanFlow",va="center",weight="bold"); a.text(98,61,"Heure : [18 h]     Arrondissement : [Tous]",va="center",ha="right",fontsize=10.5)
box(2,28,56,28,"Carte de la demande par zone"); a.text(30,41,"Carte choroplèthe\ndes zones TLC",ha="center",va="center",color=MUT)
for i,c in enumerate(("#f2f2f2","#c8c8c8","#909090","#555555")): box(4+5*i,30,5,2,fc=c)
a.text(26,31,"faible à forte",va="center",fontsize=10,color=MUT)
box(60,28,38,28,"Zones en tension")
a.text(62,49.5,"Zone        Courses   Chauffeurs   Ratio",fontsize=9.5)
for k in range(4): a.plot([62,96],[48-3.2*k]*2,color="#cccccc",lw=.8)
a.text(62,31,"Temps d'attente estimé : … min",fontsize=10.5)
box(2,2,56,24,"Prévision et réalité"); a.text(30,12,"Deux courbes par zone : demande prévue\net demande observée",ha="center",va="center",color=MUT)
box(60,2,38,24,"Chiffre d'affaires par heure"); a.text(79,12,"Histogramme horaire",ha="center",va="center",color=MUT)
save(f,"maquette.png")
