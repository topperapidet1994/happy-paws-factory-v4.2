from __future__ import annotations
import streamlit as st
import streamlit.components.v1 as components
import base64
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import letter, A4
from reportlab.lib.colors import HexColor, white, black
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from PIL import Image, ImageOps
from io import BytesIO
from pathlib import Path
import random, zipfile, re, json, hashlib, os

st.set_page_config(page_title='Happy Paws Factory | Ultimate Pro', page_icon='🐾', layout='wide')
BASE=Path(__file__).resolve().parent
ASSET=BASE/'assets'
ASSET_CATEGORIES={'Animals':['animals','animal'],'Fruits':['fruits','fruit'],'Vehicles':['vehicles','vehicle'],'Objects':['objects','images'],'Mixed':['animals','fruits','vehicles','objects','images']}
IMAGE_EXTS={'.png','.jpg','.jpeg','.webp'}
INK=HexColor('#243746'); MUTED=HexColor('#617786'); PALE=HexColor('#F3F7FA'); GOLD=HexColor('#F6C85F'); BLUE=HexColor('#DCEEF7'); PINK=HexColor('#FCE7E7'); GREEN=HexColor('#E4F2E7'); PURPLE=HexColor('#EEE8FA')

# Font fallback: DejaVu is bundled by most Linux Streamlit images; PDF uses registered TTF where available.
FONT='Helvetica'; BOLD='Helvetica-Bold'; FONT_OPTIONS={'Classic (Helvetica)':('Helvetica','Helvetica-Bold')}; FRAME_STYLE='Rounded pastel'
FRAME_OPTIONS=['Rounded pastel','Double line','Dotted classroom','Bold badge','Minimal clean']
for regular,bold in [('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf','/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'),(str(ASSET/'fonts'/'ComicNeue-Regular.ttf'),str(ASSET/'fonts'/'ComicNeue-Bold.ttf'))]:
    if Path(regular).exists() and Path(bold).exists():
        try:
            pdfmetrics.registerFont(TTFont('HPF-Regular',regular)); pdfmetrics.registerFont(TTFont('HPF-Bold',bold)); FONT='HPF-Regular'; BOLD='HPF-Bold'; FONT_OPTIONS['DejaVu Sans']=('HPF-Regular','HPF-Bold')
        except Exception: pass

for fp in sorted((ASSET/'fonts').glob('*')) if (ASSET/'fonts').exists() else []:
    if fp.suffix.lower() not in {'.ttf','.otf'}: continue
    try:
        key='HPF_'+re.sub(r'[^A-Za-z0-9]','_',fp.stem)
        pdfmetrics.registerFont(TTFont(key,str(fp)))
        FONT_OPTIONS[fp.stem]=(key,key)
    except Exception: pass

TEMPLATES=[
 ('Picture Grid','Six picture task cards','grid'),('Number Train','Four connected train cars','train'),('Ten-Frame Lab','Ten-frame counting stations','ten'),('Find & Circle','Large picture hunt rows','hunt'),('Number Path','Stepping-stone number trail','path'),('Mini Quiz','Four multiple-choice panels','quiz'),('Picture Groups','Compare picture groups','groups'),('Task Ladder','Four rising challenge steps','ladder'),('Match & Solve','Picture-to-equation matching','match'),('Count & Color','Color-by-number style panels','color'),('Missing Number','Equation puzzle strips','missing'),('Number Bonds','Part-part-whole mats','bond'),('Four Corners','Four large challenge zones','corners'),('Spin & Solve','Spinner-inspired activity wheel','spin'),('Picture Graph','Picture graph and questions','graph'),('Sort & Classify','Sort picture groups','sort'),('Number Detective','Clue cards and solve box','detective'),('Domino Math','Domino-inspired equation tiles','domino'),('Show Your Work','Large workspace with mini tasks','workspace'),('Mixed Review','Mixed skill review board','review')]
MODES=['Counting','Addition','Subtraction','Compare','Missing Numbers','Number Bonds']
MODE_LABEL={'Counting':'Count the pictures','Addition':'Add the groups','Subtraction':'Take away and solve','Compare':'Compare the numbers','Missing Numbers':'Find the missing number','Number Bonds':'Complete the number bond'}

def clean_name(s): return re.sub(r'[^A-Za-z0-9 _-]','',Path(s).stem).replace('_',' ').strip() or 'Picture'
def read_images(files):
    out=[]
    for f in files or []:
        try:
            raw=f.getvalue(); im=Image.open(BytesIO(raw)); im.verify(); im=Image.open(BytesIO(raw)).convert('RGBA')
            if im.width<20 or im.height<20: continue
            out.append({'name':clean_name(f.name),'raw':raw,'image':im,'hash':hashlib.sha1(raw).hexdigest()})
        except Exception: pass
    return out

def load_local_images(category='Mixed'):
    """Load image files recursively from the version's assets folders."""
    found=[]; seen=set()
    for folder in ASSET_CATEGORIES.get(category, ASSET_CATEGORIES['Mixed']):
        root=ASSET/folder
        if not root.exists(): continue
        for path in sorted(root.rglob('*')):
            if not path.is_file() or path.suffix.lower() not in IMAGE_EXTS: continue
            try:
                raw=path.read_bytes(); digest=hashlib.sha1(raw).hexdigest()
                if digest in seen: continue
                im=Image.open(BytesIO(raw)); im.verify(); im=Image.open(BytesIO(raw)).convert('RGBA')
                if im.width<20 or im.height<20: continue
                seen.add(digest); found.append({'name':clean_name(path.name),'raw':raw,'image':im,'hash':digest,'source':str(path.relative_to(BASE))})
            except Exception: continue
    return found

def combine_assets(uploaded, category):
    local=load_local_images(category)
    # User uploads appear first so they remain easy to prioritize.
    merged=[]; seen=set()
    for item in (uploaded or [])+local:
        if item['hash'] not in seen: merged.append(item); seen.add(item['hash'])
    return merged, local

def make_detective_case(rng, limit):
    # Three linked clues. Every displayed quantity is derived from the same solution.
    a=rng.randint(2, max(3, min(6,limit//2+2)))
    add=rng.randint(1, min(3,max(1,limit-a)))
    b=a+add
    less=rng.randint(1,min(2,max(1,b-1)))
    d=b-less
    return {'apple':a,'banana':b,'orange':d,'total':a+b+d,
            'clues':[f'There are {a} apples.',f'There are {add} more bananas than apples.',f'There is {less} fewer orange(s) than bananas.']}

def make_detective_pdf(page_count, brand, title, paper, assets, bw, limit):
    size=A4 if paper=='A4' else letter; out=BytesIO(); c=canvas.Canvas(out,pagesize=size); w,h=size; answer=[]
    for page in range(1,page_count+1):
        rng=random.Random(314159+page*104729)
        draw_header(c,w,h,brand,title,'Counting',page,page_count,'Math Detectives')
        text(c,'READ THE CLUES. SOLVE EACH MYSTERY!',w/2,h-139,12,True,INK,'center')
        cases=[]
        top=h-164; gap=12; card_h=(top-58-3*gap)/4
        for i in range(4):
            case=make_detective_case(rng,limit); y=top-(i+1)*card_h-i*gap
            rounded(c,34,y,w-68,card_h,white,HexColor('#BFCFD8'),10)
            c.setFillColor([BLUE,GREEN,PINK,PURPLE][i%4]); c.circle(52,y+card_h-17,10,fill=1,stroke=0)
            text(c,str(i+1),52,y+card_h-20,8,True,INK,'center')
            # Three clues, written in plain language and based on the same values.
            cy=y+card_h-35
            for clue in case['clues']:
                text(c,'• '+clue,48,cy,8,False,INK); cy-=14
            # three distinct picture labels with answer spaces
            labels=[('Apples',case['apple']),('Bananas',case['banana']),('Oranges',case['orange'])]
            sx=48; by=y+30
            for j,(label,val) in enumerate(labels):
                xx=sx+j*((w-112)/3)
                text(c,label,xx,by+13,8,True,MUTED)
                text(c,'Count: ______',xx,by,8,True,INK)
            text(c,'TOTAL: __________',w-48,y+12,9,True,INK,'right')
            cases.append({'case':i+1,'apples':case['apple'],'bananas':case['banana'],'oranges':case['orange'],'total':case['total'],'clues':case['clues']})
        answer.append({'page':page,'cases':cases}); c.showPage()
    c.save(); return out.getvalue(),answer

def make_detective_answer_pdf(answer_pages,brand,title,paper):
    size=A4 if paper=='A4' else letter; out=BytesIO(); c=canvas.Canvas(out,pagesize=size); w,h=size
    for start in range(0,len(answer_pages),2):
        c.setFillColor(PALE); c.rect(0,h-100,w,100,fill=1,stroke=0)
        text(c,brand,40,h-43,10,True,MUTED); text(c,'Math Detectives — Answer Key',40,h-72,16,True,INK)
        text(c,title[:65],w-40,h-52,8,False,MUTED,'right'); y=h-130
        for page in answer_pages[start:start+2]:
            text(c,f"Page {page['page']}",42,y,10,True,INK); y-=17
            for case in page['cases']:
                text(c,f"Case {case['case']}: Apples {case['apples']} | Bananas {case['bananas']} | Oranges {case['oranges']} | Total {case['total']}",54,y,8,False,INK); y-=13
            y-=12
        c.showPage()
    c.save(); return out.getvalue()

def fit_image(c,asset,x,y,w,h,bw=False):
    try:
        im=Image.open(BytesIO(asset['raw'])).convert('RGBA')
        # White matte for transparent PNG, no black background in PDF.
        matte=Image.new('RGBA',im.size,(255,255,255,255)); matte.alpha_composite(im); im=matte.convert('RGB')
        if bw: im=ImageOps.grayscale(im).convert('RGB')
        iw,ih=im.size; scale=min(w/iw,h/ih); dw,dh=iw*scale,ih*scale
        c.drawImage(ImageReader(im),x+(w-dw)/2,y+(h-dh)/2,dw,dh,mask='auto')
    except Exception: c.setStrokeColor(MUTED); c.rect(x,y,w,h,stroke=1,fill=0); c.setFont(FONT,7); c.drawCentredString(x+w/2,y+h/2,'Image unavailable')

def text(c,s,x,y,size=10,bold=False,color=INK,align='left'):
    c.setFont(BOLD if bold else FONT,size); c.setFillColor(color)
    s=str(s)
    if align=='center': c.drawCentredString(x,y,s)
    elif align=='right': c.drawRightString(x,y,s)
    else: c.drawString(x,y,s)

def rounded(c,x,y,w,h,fill=white,stroke=HexColor('#C9D7DF'),r=10):
    c.setFillColor(fill); c.setStrokeColor(stroke)
    if FRAME_STYLE=='Double line':
        c.setLineWidth(1.5); c.roundRect(x,y,w,h,r,fill=1,stroke=1); c.setLineWidth(.55); c.roundRect(x+4,y+4,w-8,h-8,max(3,r-3),fill=0,stroke=1)
    elif FRAME_STYLE=='Dotted classroom':
        c.setDash(2,2); c.setLineWidth(1.2); c.roundRect(x,y,w,h,r,fill=1,stroke=1); c.setDash()
    elif FRAME_STYLE=='Bold badge':
        c.setLineWidth(2.2); c.roundRect(x,y,w,h,r,fill=1,stroke=1)
    elif FRAME_STYLE=='Minimal clean':
        c.setLineWidth(.5); c.rect(x,y,w,h,fill=1,stroke=1)
    else:
        c.setLineWidth(1); c.roundRect(x,y,w,h,r,fill=1,stroke=1)

def draw_header(c,w,h,brand,title,mode,pno,total,layout):
    # fixed header/footer bands; content never enters these zones
    c.setFillColor(PALE); c.roundRect(28,h-104,w-56,76,12,fill=1,stroke=0)
    text(c,brand[:50],42,h-43,8,True,MUTED)
    text(c,f'{pno:02d} / {total:02d}',w-42,h-43,8,True,MUTED,'right')
    # title constrained to one line by fitting font size
    t=title[:72]; fs=17
    while fs>10 and pdfmetrics.stringWidth(t,BOLD,fs)>w-90: fs-=1
    text(c,t,42,h-66,fs,True,INK)
    text(c,f'{MODE_LABEL[mode]}  •  {layout}',42,h-88,8,False,MUTED)
    c.setStrokeColor(HexColor('#D7E1E7')); c.line(32,35,w-32,35)
    text(c,'Name: __________________________________',36,20,8,False,MUTED)
    text(c,'Happy Paws Learning',w-36,20,8,True,MUTED,'right')

def make_item(mode,limit,rng):
    if mode=='Counting': return {'a':rng.randint(1,10),'b':0,'ans':None,'op':'count'}
    if mode=='Addition':
        a=rng.randint(1,max(1,limit-1)); b=rng.randint(1,max(1,limit-a)); return {'a':a,'b':b,'ans':a+b,'op':'+'}
    if mode=='Subtraction':
        a=rng.randint(2,limit); b=rng.randint(1,a); return {'a':a,'b':b,'ans':a-b,'op':'−'}
    if mode=='Compare':
        a=rng.randint(1,limit); b=rng.randint(1,limit); return {'a':a,'b':b,'ans':'>' if a>b else '<' if a<b else '=', 'op':'compare'}
    if mode=='Missing Numbers':
        a=rng.randint(1,max(1,limit-1)); b=rng.randint(1,max(1,limit-a)); return {'a':a,'b':b,'ans':b,'total':a+b,'op':'missing'}
    a=rng.randint(1,max(1,limit-1)); b=rng.randint(1,max(1,limit-a)); return {'a':a,'b':b,'ans':a+b,'op':'bond'}

def answer_string(it,mode):
    if mode=='Counting': return str(it['a'])
    if mode=='Compare': return it['ans']
    if mode=='Missing Numbers': return str(it['b'])
    if mode=='Number Bonds': return str(it['ans'])
    return str(it['ans'])

def draw_pic_row(c,asset,x,y,count,bw,icon=23,gap=3):
    # show exact count as clear individual image tiles
    for j in range(count): fit_image(c,asset,x+j*(icon+gap),y,icon,icon,bw)

def draw_activity(c,box,idx,it,mode,asset,bw,kind,rng):
    x,y,w,h=box
    palette=[BLUE,GREEN,PINK,PURPLE,HexColor('#FFF3D6')]
    rounded(c,x,y,w,h,white,HexColor('#C8D6DE'),9)
    c.setFillColor(palette[(idx-1)%len(palette)]); c.circle(x+15,y+h-15,9,fill=1,stroke=0)
    text(c,idx,x+15,y+h-18,7,True,INK,'center')
    # visual occupies a dedicated left/top region; text and response occupy a separate region
    if mode=='Counting':
        count=it['a']; cols=min(5,max(1,int((w-28)//27))); rows=(count+cols-1)//cols; icon=min(24,(w-28-(cols-1)*3)/cols)
        for j in range(count):
            rr=j//cols; cc=j%cols
            fit_image(c,asset,x+12+cc*(icon+3),y+h-38-(rr+1)*(icon+3),icon,icon,bw)
        text(c,'Count the pictures.',x+12,y+12,9,True)
        text(c,'Answer: __________',x+w-12,y+12,10,True,INK,'right')
    else:
        # Two separate picture groups, or one picture for missing number / number bond.
        picw=min(46,w*.18); pich=min(42,h*.42); py=y+h-pich-28
        fit_image(c,asset,x+12,py,picw,pich,bw)
        if mode in ('Addition','Subtraction','Compare'):
            fit_image(c,asset,x+picw+24,py,picw,pich,bw)
            draw_pic_row(c,asset,x+12,py-19,min(it['a'],10),bw,12,1)
            draw_pic_row(c,asset,x+picw+24,py-19,min(it['b'],10),bw,12,1)
        label=MODE_LABEL[mode]
        text(c,label,x+12,y+12,8,True,MUTED)
        if mode=='Addition': expr=f"{it['a']} + {it['b']} = ______"
        elif mode=='Subtraction': expr=f"{it['a']} − {it['b']} = ______"
        elif mode=='Compare': expr=f"{it['a']}   ______   {it['b']}"
        elif mode=='Missing Numbers': expr=f"{it['a']} + ______ = {it['total']}"
        else: expr=f"{it['a']} + {it['b']} = ______"
        fs=18 if w>180 else 14
        text(c,expr,x+w-12,y+12,fs,True,INK,'right')

def template_boxes(kind,w,h):
    # Content area fixed between y=54..h-125. 20 genuinely different compositions.
    L,R=36,w-36; B,T=54,h-125; W=R-L; H=T-B; g=10
    def grid(cols,rows):
        cw=(W-g*(cols-1))/cols; ch=(H-g*(rows-1))/rows
        return [(L+j*(cw+g), B+(rows-1-i)*(ch+g), cw,ch) for i in range(rows) for j in range(cols)]
    if kind=='grid': return grid(2,3)
    if kind=='train':
        ch=(H-3*g)/4; return [(L,B+i*(ch+g),W,ch) for i in range(4)]
    if kind=='ten': return grid(2,2)
    if kind=='hunt':
        ch=(H-3*g)/4; return [(L,B+i*(ch+g),W,ch) for i in range(4)]
    if kind=='path': return [(L,B+H*.70,W*.46,H*.27),(L+W*.54,B+H*.70,W*.46,H*.27),(L+W*.27,B+H*.36,W*.46,H*.27),(L,B,W*.46,H*.27),(L+W*.54,B,W*.46,H*.27)]
    if kind=='quiz': return grid(2,2)
    if kind=='groups': return [(L,B+H*.53,W*.48,H*.42),(L+W*.52,B+H*.53,W*.48,H*.42),(L,B,W*.48,H*.48),(L+W*.52,B,W*.48,H*.48)]
    if kind=='ladder':
        return [(L+i*W*.055,B+i*H*.245,W*(.72+i*.07),H*.22) for i in range(4)]
    if kind=='match': return grid(2,3)
    if kind=='color': return grid(2,2)
    if kind=='missing':
        ch=(H-4*g)/5; return [(L,B+i*(ch+g),W,ch) for i in range(5)]
    if kind=='bond': return grid(2,2)
    if kind=='corners': return grid(2,2)
    if kind=='spin': return [(L+W*.25,B+H*.53,W*.5,H*.43),(L,B,W*.48,H*.47),(L+W*.52,B,W*.48,H*.47)]
    if kind=='graph': return [(L,B+H*.48,W,H*.48),(L,B,W*.48,H*.44),(L+W*.52,B,W*.48,H*.44)]
    if kind=='sort': return grid(2,2)
    if kind=='detective': return [(L,B+H*.58,W,H*.36),(L,B+H*.30,W*.48,H*.24),(L+W*.52,B+H*.30,W*.48,H*.24),(L,B,W,H*.25)]
    if kind=='domino': return grid(2,3)
    if kind=='workspace': return [(L,B+H*.38,W,H*.60),(L,B,W*.48,H*.33),(L+W*.52,B,W*.48,H*.33)]
    return grid(2,3)

def make_pdf(page_specs,brand,title,mode,paper,bw,limit):
    size=A4 if paper=='A4' else letter; out=BytesIO(); c=canvas.Canvas(out,pagesize=size); w,h=size; answer_pages=[]
    for pno,spec in enumerate(page_specs,1):
        template=TEMPLATES[(pno-1)%20]; name,desc,kind=template
        draw_header(c,w,h,brand,title,mode,pno,len(page_specs),name)
        boxes=template_boxes(kind,w,h); rng=random.Random(982451+pno*7919)
        items=[]
        for idx,box in enumerate(boxes,1):
            it=make_item(mode,limit,rng); asset=spec['assets'][(idx-1)%len(spec['assets'])]
            draw_activity(c,box,idx,it,mode,asset,bw,kind,rng)
            items.append({'item':idx,'answer':answer_string(it,mode),'prompt':MODE_LABEL[mode]})
        answer_pages.append({'page':pno,'template':name,'items':items}); c.showPage()
    c.save(); return out.getvalue(),answer_pages

def make_answer_pdf(answer_pages,brand,title,paper):
    size=A4 if paper=='A4' else letter; out=BytesIO(); c=canvas.Canvas(out,pagesize=size); w,h=size
    for start in range(0,len(answer_pages),2):
        c.setFillColor(PALE); c.rect(0,h-100,w,100,fill=1,stroke=0)
        text(c,brand,40,h-43,10,True,MUTED); text(c,'Answer Key',40,h-72,20,True,INK)
        text(c,title[:70],w-40,h-52,9,False,MUTED,'right'); y=h-130
        for page in answer_pages[start:start+2]:
            text(c,f"Page {page['page']} — {page['template']}",42,y,11,True,INK); y-=20
            for item in page['items']:
                text(c,f"{item['item']}. {item['answer']}",58,y,9,False,INK); y-=14
            y-=15
        c.showPage()
    c.save(); return out.getvalue()

def cover_png(brand,title,pages,mode):
    im=Image.new('RGB',(1800,1800),'#F3F7FA'); from PIL import ImageDraw,ImageFont
    d=ImageDraw.Draw(im)
    try: f1=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',74); f2=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',42)
    except: f1=ImageFont.load_default(); f2=ImageFont.load_default()
    d.rounded_rectangle((55,55,1745,1745),radius=70,fill='white',outline='#243746',width=10)
    d.rounded_rectangle((110,110,1690,510),radius=55,fill='#FFF0C9')
    for txt,y,font in [(brand[:40],195,f2),(title[:46],300,f1)]:
        bb=d.textbbox((0,0),txt,font=font); d.text(((1800-(bb[2]-bb[0]))/2,y),txt,font=font,fill='#243746')
    d.text((310,660),mode.upper()+' • PRINTABLE ACTIVITIES',font=f2,fill='#243746')
    d.rounded_rectangle((280,900,1520,1210),radius=45,fill='#DCEEF7',outline='#243746',width=5)
    txt=f'{pages} PRINTABLE PAGES'; bb=d.textbbox((0,0),txt,font=f1); d.text(((1800-(bb[2]-bb[0]))/2,1000),txt,font=f1,fill='#243746')
    d.text((410,1450),'NO PREP  •  PRINT & GO',font=f2,fill='#243746')
    b=BytesIO(); im.save(b,format='PNG'); return b.getvalue()

def listing_copy(title,mode,pages):
    return f"""TITLE\n{title} | Kindergarten {mode} Worksheets | No Prep Math Activities\n\nDESCRIPTION\nMake math practice engaging with this printable kindergarten resource. This set includes {pages} worksheet pages focused on {mode.lower()}. Designed for classroom practice, centers, review, homework, or independent work.\n\nWHAT'S INCLUDED\n- {pages} printable worksheet pages\n- Answer key PDF\n- Print-ready PDF files\n\nSKILLS\n- Number sense and early math practice\n- Visual problem solving\n- Independent practice\n\nPLEASE NOTE\nReview every page, answer, image license, and grade-level fit before publishing. This listing text is a draft; verify marketplace policies and your rights to all uploaded artwork."""

def live_svg_preview(page_no,title,mode,font_name,frame_name,paper_name,assets=None):
    """Browser-rendered, immediately refreshed visual preview (not a PDF download)."""
    W,H=(816,1056) if paper_name=='US Letter' else (794,1123)
    name,desc,kind=TEMPLATES[(page_no-1)%20]
    # Twenty compositions with different geometry and task identity.
    layouts={
      'grid':[(.05,.21,.43,.28),(.52,.21,.43,.28),(.05,.53,.43,.28),(.52,.53,.43,.28)],
      'train':[(.06,.18,.88,.16),(.06,.38,.88,.16),(.06,.58,.88,.16),(.06,.78,.88,.16)],
      'ten':[(.06,.20,.42,.30),(.52,.20,.42,.30),(.06,.55,.42,.30),(.52,.55,.42,.30)],
      'hunt':[(.05,.18,.90,.16),(.05,.38,.90,.16),(.05,.58,.90,.16),(.05,.78,.90,.16)],
      'path':[(.05,.20,.40,.19),(.55,.20,.40,.19),(.30,.42,.40,.19),(.05,.65,.40,.19),(.55,.65,.40,.19)],
      'quiz':[(.05,.20,.43,.29),(.52,.20,.43,.29),(.05,.53,.43,.29),(.52,.53,.43,.29)],
      'groups':[(.05,.20,.43,.32),(.52,.20,.43,.32),(.05,.56,.90,.26)],
      'ladder':[(.05,.18,.65,.16),(.14,.38,.68,.16),(.23,.58,.68,.16),(.32,.78,.63,.16)],
      'match':[(.05,.20,.40,.29),(.55,.20,.40,.29),(.05,.53,.40,.29),(.55,.53,.40,.29)],
      'color':[(.05,.20,.43,.30),(.52,.20,.43,.30),(.05,.55,.43,.30),(.52,.55,.43,.30)],
      'missing':[(.05,.17,.90,.12),(.05,.34,.90,.12),(.05,.51,.90,.12),(.05,.68,.90,.12),(.05,.85,.90,.09)],
      'bond':[(.05,.20,.43,.30),(.52,.20,.43,.30),(.05,.55,.43,.30),(.52,.55,.43,.30)],
      'corners':[(.05,.20,.43,.30),(.52,.20,.43,.30),(.05,.55,.43,.30),(.52,.55,.43,.30)],
      'spin':[(.27,.19,.46,.35),(.05,.58,.40,.25),(.55,.58,.40,.25)],
      'graph':[(.05,.18,.90,.42),(.05,.65,.43,.22),(.52,.65,.43,.22)],
      'sort':[(.05,.20,.43,.30),(.52,.20,.43,.30),(.05,.55,.43,.30),(.52,.55,.43,.30)],
      'detective':[(.05,.18,.90,.28),(.05,.50,.43,.20),(.52,.50,.43,.20),(.05,.74,.90,.16)],
      'domino':[(.05,.20,.43,.29),(.52,.20,.43,.29),(.05,.53,.43,.29),(.52,.53,.43,.29)],
      'workspace':[(.05,.18,.90,.47),(.05,.69,.43,.18),(.52,.69,.43,.18)],
      'review':[(.05,.18,.28,.29),(.36,.18,.28,.29),(.67,.18,.28,.29),(.05,.53,.43,.29),(.52,.53,.43,.29)]}
    labels={'grid':['COUNT & WRITE','LOOK CLOSELY','ADD GROUPS','CHECK IT'],'train':['ENGINE','CAR 1','CAR 2','FINISH LINE'],'ten':['FILL THE FRAME','COUNT THE DOTS','MAKE TEN','WRITE IT'],'hunt':['FIND IT','COUNT IT','COMPARE IT','RECORD IT'],'path':['START','STEP 1','STEP 2','STEP 3','FINISH'],'quiz':['CHOICE A','CHOICE B','CHOICE C','CHOICE D'],'groups':['GROUP A','GROUP B','COMPARE'],'ladder':['WARM UP','LEVEL 1','LEVEL 2','BOSS CHALLENGE'],'match':['MATCH','CONNECT','SOLVE','CHECK'],'color':['COLOR & COUNT','SHADE THE SET','FIND TOTAL','WRITE'],'missing':['FIND THE GAP','WHAT IS MISSING?','COMPLETE IT','THINK AGAIN','EXIT TICKET'],'bond':['PART','PART','WHOLE','NUMBER BOND'],'corners':['NORTH','EAST','SOUTH','WEST'],'spin':['SPIN & SOLVE','TASK A','TASK B'],'graph':['PICTURE GRAPH','READ THE GRAPH','ANSWER'],'sort':['SORT BY SIZE','SORT BY TYPE','COUNT EACH SET','COMPARE'],'detective':['CASE FILE','CLUE 1','CLUE 2','FINAL REPORT'],'domino':['DOMINO 1','DOMINO 2','DOMINO 3','DOMINO 4'],'workspace':['SHOW YOUR THINKING','TRY IT','EXPLAIN'],'review':['REVIEW 1','REVIEW 2','REVIEW 3','MIX IT UP','EXIT TICKET']}
    font="'Comic Sans MS', 'Trebuchet MS', sans-serif" if 'Comic' in font_name else ('Georgia,serif' if 'Serif' in font_name else 'Arial,sans-serif')
    edge={'Rounded pastel':'#89A7B7','Double line':'#486879','Dotted classroom':'#78909C','Bold badge':'#263B4A','Minimal clean':'#B7C5CC'}.get(frame_name,'#89A7B7')
    dash='stroke-dasharray="5 5"' if frame_name=='Dotted classroom' else ''
    a=[f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="100%" style="max-width:760px;background:#fff;border-radius:18px;box-shadow:0 10px 30px #263b4a22;font-family:{font}">',f'<rect x="15" y="15" width="{W-30}" height="{H-30}" rx="22" fill="white" stroke="{edge}" stroke-width="4"/>',f'<rect x="32" y="32" width="{W-64}" height="115" rx="17" fill="#EDF5F8"/>',f'<text x="52" y="66" font-size="16" fill="#617786" font-weight="bold">HAPPY PAWS LEARNING</text>',f'<text x="52" y="111" font-size="29" fill="#263B4A" font-weight="bold">{title[:35]}</text>',f'<text x="{W-50}" y="67" text-anchor="end" font-size="14" fill="#617786">PAGE {page_no:02d} • {name.upper()}</text>',f'<text x="48" y="178" font-size="18" font-weight="bold" fill="#263B4A">{MODE_LABEL[mode].upper()} — LOOK, THINK &amp; SOLVE!</text>']
    colors=['#E6F3FA','#EAF5E9','#FCEBEC','#F0EAF9','#FFF3D8']
    for i,(x,y,w,h) in enumerate(layouts[kind]):
        X,Y,WW,HH=x*W,y*H,w*W,h*H; rr=2 if frame_name=='Minimal clean' else 15
        a.append(f'<rect x="{X:.0f}" y="{Y:.0f}" width="{WW:.0f}" height="{HH:.0f}" rx="{rr}" fill="white" stroke="{edge}" stroke-width="{3 if frame_name=="Bold badge" else 2}" {dash}/>')
        a.append(f'<rect x="{X+10:.0f}" y="{Y+9:.0f}" width="{min(WW-20,220):.0f}" height="29" rx="9" fill="{colors[i%5]}"/>')
        a.append(f'<text x="{X+20:.0f}" y="{Y+29:.0f}" font-size="14" font-weight="bold" fill="#263B4A">{labels[kind][i%len(labels[kind])]}</text>')
        n=3+(page_no*3+i*2)%6; tile=min(WW/(n+2),HH*.32,70); start=X+(WW-n*(tile+5))/2; cy=Y+HH*.48
        for j in range(min(n,8)):
            xx=start+j*(tile+5)
            if assets:
                import base64 as _b64
                chosen=assets[(page_no*2+i+j)%len(assets)]
                mime='image/png'
                try:
                    fmt=Image.open(BytesIO(chosen['raw'])).format or 'PNG'
                    mime={'JPEG':'image/jpeg','WEBP':'image/webp'}.get(fmt,'image/png')
                except Exception: pass
                uri='data:'+mime+';base64,'+_b64.b64encode(chosen['raw']).decode('ascii')
                a.append(f'<image href="{uri}" x="{xx:.1f}" y="{cy-tile/2:.1f}" width="{tile:.1f}" height="{tile:.1f}" preserveAspectRatio="xMidYMid meet"/>')
            else:
                a.append(f'<circle cx="{xx+tile/2:.1f}" cy="{cy:.1f}" r="{tile*.38:.1f}" fill="{colors[(i+j)%5]}" stroke="{edge}" stroke-width="1.4"/>')
                a.append(f'<text x="{xx+tile/2:.1f}" y="{cy+tile*.15:.1f}" text-anchor="middle" font-size="{tile*.45:.1f}" fill="#263B4A">✿</text>')
        a.append(f'<text x="{X+WW/2:.0f}" y="{Y+HH-15:.0f}" text-anchor="middle" font-size="16" font-weight="bold" fill="#263B4A">Answer: __________________</text>')
    a.append(f'<text x="48" y="{H-45}" font-size="14" fill="#617786">Name: ______________________________</text><text x="{W-48}" y="{H-45}" text-anchor="end" font-size="14" fill="#617786">Happy Paws Learning</text></svg>')
    return ''.join(a)

def show_pdf_preview(pdf_bytes, height=900):
    """Render the generated PDF directly inside the app; download is optional."""
    encoded = base64.b64encode(pdf_bytes).decode("ascii")
    html = f"""
    <div style="border:1px solid #d7e1e7;border-radius:14px;overflow:hidden;background:#f4f7f9">
      <div style="padding:10px 14px;font-weight:700;color:#243746">📄 Live worksheet preview</div>
      <iframe src="data:application/pdf;base64,{encoded}"
              width="100%" height="{height}px"
              style="border:0;background:white" type="application/pdf">
      </iframe>
    </div>
    """
    components.html(html, height=height+55, scrolling=True)

st.markdown("""<style>
.block-container{padding-top:1.4rem;padding-bottom:2rem;max-width:1200px}
[data-testid="stSidebar"]{background:#f4f8fb}
.hero{padding:1.25rem 1.5rem;border-radius:20px;background:linear-gradient(120deg,#e5f3fb,#fff2d6);border:1px solid #d8e6ed;margin-bottom:1rem}
.hero h1{margin:0;color:#243746;font-size:2rem}.hero p{margin:.35rem 0 0;color:#617786}
div.stButton>button[kind="primary"]{border-radius:12px;font-weight:700;min-height:3rem}
</style>
<div class="hero"><h1>🐾 Happy Paws Factory</h1><p>ULTIMATE PRO • Printable worksheet studio for Teachers Pay Teachers</p></div>""",unsafe_allow_html=True)
with st.sidebar:
    st.header('⚙️ Project settings')
    brand=st.text_input('Store / brand name','Happy Paws Learning')
    subject=st.selectbox('Product type',['Math Worksheets','Math Detectives'])
    title=st.text_input('Product title','Kindergarten Math Worksheets' if subject=='Math Worksheets' else 'Math Detectives — Read the Clues')
    if subject=='Math Worksheets':
        mode=st.selectbox('Worksheet skill',MODES,format_func=lambda m:{'Counting':'Counting','Addition':'Addition','Subtraction':'Subtraction','Compare':'Compare numbers','Missing Numbers':'Missing numbers','Number Bonds':'Number bonds'}[m])
    else: mode='Counting'
    pages=st.number_input('Number of pages',min_value=1,max_value=200,value=20,step=1)
    limit=st.slider('Number range / difficulty',min_value=5,max_value=20,value=10)
    paper=st.selectbox('Paper size',['US Letter','A4'])
    bw=st.radio('Artwork style',['Black & white','Color'])=='Black & white'
    font_choice=st.selectbox('Worksheet font', ['Classic (Helvetica)','DejaVu Sans','Comic-style preview','Serif'] + [n for n in FONT_OPTIONS if n not in ['Classic (Helvetica)','DejaVu Sans']])
    frame_choice=st.selectbox('Worksheet border / frame',FRAME_OPTIONS)
    preview_page=st.number_input('Preview page design',1,int(pages),1)
    if font_choice in FONT_OPTIONS: FONT,BOLD=FONT_OPTIONS[font_choice]
    elif font_choice=='Serif': FONT,BOLD='Times-Roman','Times-Bold'
    else: FONT,BOLD='Helvetica','Helvetica-Bold'
    FRAME_STYLE=frame_choice

st.subheader('1. Image library')
cat=st.selectbox('Choose image category',['Animals','Fruits','Vehicles','Objects','Mixed'])
uploads=st.file_uploader('Upload extra PNG / JPG / WEBP images (optional)',type=['png','jpg','jpeg','webp'],accept_multiple_files=True)
uploaded=read_images(uploads)
assets,local_assets=combine_assets(uploaded,cat)
col1,col2,col3=st.columns(3)
col1.metric('Images available',len(assets)); col2.metric('From asset folders',len(local_assets)); col3.metric('Uploaded this session',len(uploaded))
if assets:
    st.success('Image library ready. Images from your existing assets folders are loaded automatically.')
    with st.expander('Preview image library',expanded=False):
        cols=st.columns(min(6,len(assets)))
        for i,a in enumerate(assets[:60]):
            with cols[i%len(cols)]: st.image(a['image'],caption=a['name'],use_container_width=True)
else:
    st.warning('ยังไม่พบภาพใน assets/'+cat.lower()+' และยังไม่มีภาพอัปโหลด กรุณาเพิ่มภาพในโฟลเดอร์ assets หรืออัปโหลดภาพด้านบน')

st.subheader('2. Production settings')
image_mode=st.radio('Image assignment',['Automatic rotation','Assign images by page'],horizontal=True,disabled=(subject=='Math Detectives'))
manual={}
if assets and image_mode=='Assign images by page' and subject=='Math Worksheets':
    for start_page in range(1,int(pages)+1,10):
        with st.expander(f'Pages {start_page}–{min(start_page+9,int(pages))}',expanded=(start_page==1)):
            cols=st.columns(2)
            for j,pno in enumerate(range(start_page,min(start_page+10,int(pages)+1))):
                with cols[j%2]: manual[pno]=st.selectbox(f'Page {pno}',range(len(assets)),format_func=lambda i:assets[i]['name'],key=f'imgpage_{pno}')

if subject=='Math Detectives':
    st.info('แต่ละหน้า มี 4 คดี แต่ละคดีมีคำใบ้ 3 ข้อที่เชื่อมโยงกัน เด็กต้องหาจำนวนผลไม้แต่ละชนิดและหาผลรวม โดยเฉลยคำนวณจากคำใบ้จริง')
else:
    st.info('มี 20 โครงสร้างหน้าแตกต่างกันตามลำดับหน้า พร้อมโจทย์ที่สุ่มแยกต่อหน้า')

st.subheader('3. Live design preview')
st.caption('ปรับฟอนต์ กรอบ หรือเลือกหน้า แล้วภาพตัวอย่างจะเปลี่ยนทันทีบนหน้าเว็บ ไม่ต้องกดดาวน์โหลด')
components.html(live_svg_preview(int(preview_page),title,mode,font_choice,frame_choice,paper,assets),height=900,scrolling=True)
st.subheader('4. Preview & production')
if subject=='Math Worksheets':
    st.caption('Worksheet PDF + Answer Key + TPT cover PNG + listing draft + production report')
else:
    st.caption('Math Detectives PDF + calculated answer key + TPT cover PNG + listing draft + production report')

if st.button('🔍 Create 1-page preview',use_container_width=True,disabled=(subject=='Math Worksheets' and not assets)):
    if subject=='Math Detectives':
        pdf,ap=make_detective_pdf(1,brand,title,paper,assets,bw,int(limit)); ans=make_detective_answer_pdf(ap,brand,title,paper)
    else:
        specs=[{'assets':[assets[0]]}]; pdf,ap=make_pdf(specs,brand,title,mode,paper,bw,int(limit)); ans=make_answer_pdf(ap,brand,title,paper)
    st.session_state['preview_pdf']=pdf; st.session_state['preview_answer']=ans
if 'preview_pdf' in st.session_state:
    st.success('ตัวอย่างพร้อมแล้ว — แสดงตัวอย่างบนหน้าเว็บด้านล่างทันที ไม่ต้องดาวน์โหลดก่อน')
    show_pdf_preview(st.session_state['preview_pdf'], 850)
    c1,c2=st.columns(2)
    c1.download_button('⬇️ Download preview PDF',st.session_state['preview_pdf'],'HPF_Preview.pdf','application/pdf',use_container_width=True)
    c2.download_button('⬇️ Download preview answer key',st.session_state['preview_answer'],'HPF_Preview_Answer_Key.pdf','application/pdf',use_container_width=True)

generate_disabled=(subject=='Math Worksheets' and not assets)
if st.button('🚀 Generate complete TPT product pack',type='primary',use_container_width=True,disabled=generate_disabled):
    with st.spinner('Building your complete product pack...'):
        if subject=='Math Detectives':
            pdf,ap=make_detective_pdf(int(pages),brand,title,paper,assets,bw,int(limit)); ans=make_detective_answer_pdf(ap,brand,title,paper)
        else:
            specs=[]
            for pno in range(1,int(pages)+1):
                if image_mode=='Assign images by page': chosen=[assets[manual.get(pno,0)]]
                else:
                    offset=(pno-1)%len(assets); chosen=[assets[(offset+j)%len(assets)] for j in range(min(4,len(assets)))]
                specs.append({'assets':chosen})
            pdf,ap=make_pdf(specs,brand,title,mode,paper,bw,int(limit)); ans=make_answer_pdf(ap,brand,title,paper)
        cover=cover_png(brand,title,int(pages),subject if subject=='Math Detectives' else mode)
        listing=listing_copy(title,subject if subject=='Math Detectives' else mode,int(pages))
        pkg=BytesIO()
        with zipfile.ZipFile(pkg,'w',zipfile.ZIP_DEFLATED) as z:
            z.writestr('01_Worksheets.pdf',pdf); z.writestr('02_Answer_Key.pdf',ans); z.writestr('03_TPT_Cover.png',cover); z.writestr('04_TPT_Listing_Draft.txt',listing)
            report={'product_type':subject,'pages':int(pages),'mode':mode,'paper':paper,'number_range':int(limit),'font':font_choice,'frame':frame_choice,'answer_pages':ap,'layout_sequence':([TEMPLATES[i%20][0] for i in range(int(pages))] if subject=='Math Worksheets' else ['4 clue cases per page']*int(pages)),'images_used':[a.get('source',a['name']) for a in assets]}
            z.writestr('05_Production_Report.json',json.dumps(report,indent=2,ensure_ascii=False))
            z.writestr('06_REVIEW_BEFORE_SELLING.txt','Proofread all questions and answers. Print-test at actual size. Check image ownership/licensing and marketplace policies. Verify grade-level suitability before publishing.')
        st.session_state['final_zip']=pkg.getvalue(); st.session_state['final_pdf']=pdf; st.session_state['final_ans']=ans; st.session_state['final_cover']=cover; st.session_state['final_listing']=listing
    st.success(f'สร้างชุดงาน {int(pages)} หน้า พร้อมเฉลย ปก และคำอธิบายสินค้าเรียบร้อย')
if 'final_zip' in st.session_state:
    st.subheader('4. Live preview — generated worksheets')
    st.caption('เปิดดูตัวอย่าง PDF บนหน้าเว็บได้ทันที โดยไม่ต้องดาวน์โหลด')
    show_pdf_preview(st.session_state['final_pdf'], 950)
    st.download_button('📦 Download complete TPT pack (ZIP)',st.session_state['final_zip'],'Happy_Paws_Factory_Ultimate_Pro_Pack.zip','application/zip',type='primary',use_container_width=True)
    with st.expander('Download individual files'):
        st.download_button('Worksheets PDF',st.session_state['final_pdf'],'Worksheets.pdf','application/pdf')
        st.download_button('Answer Key PDF',st.session_state['final_ans'],'Answer_Key.pdf','application/pdf')
        st.download_button('TPT Cover PNG',st.session_state['final_cover'],'TPT_Cover.png','image/png')
        st.download_button('Listing Draft TXT',st.session_state['final_listing'],'TPT_Listing_Draft.txt','text/plain')

with st.expander('📌 Notes & troubleshooting'):
    st.markdown("""- ระบบค้นหารูปภาพแบบ recursive จาก `assets/animals`, `assets/fruits`, `assets/vehicles`, `assets/objects`, `assets/images` รวมถึงโฟลเดอร์ย่อย
- ถ้าใช้ Streamlit Community Cloud ต้อง commit โฟลเดอร์ assets เข้า GitHub repository เดียวกับ app.py
- ไฟล์ภาพที่อัปโหลดผ่านหน้าเว็บจะอยู่เฉพาะ session ปัจจุบัน ส่วนภาพใน GitHub assets จะอ่านได้ทุกครั้ง
- Math Detectives สร้างคำใบ้จากค่าคำตอบชุดเดียวกันและคำนวณเฉลยตามความสัมพันธ์จริง
- ตรวจสอบ PDF และสิทธิ์การใช้ภาพก่อนนำไปจำหน่ายบน TPT""")
