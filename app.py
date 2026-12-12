from __future__ import annotations
import streamlit as st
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
FONT='Helvetica'; BOLD='Helvetica-Bold'
for regular,bold in [('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf','/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'),(str(ASSET/'fonts'/'ComicNeue-Regular.ttf'),str(ASSET/'fonts'/'ComicNeue-Bold.ttf'))]:
    if Path(regular).exists() and Path(bold).exists():
        try:
            pdfmetrics.registerFont(TTFont('HPF-Regular',regular)); pdfmetrics.registerFont(TTFont('HPF-Bold',bold)); FONT='HPF-Regular'; BOLD='HPF-Bold'; break
        except Exception: pass

TEMPLATES=[
 ('Picture Grid','Six picture task cards','grid'),('Number Train','Four connected train cars','train'),('Ten-Frame Lab','Ten-frame counting stations','ten'),('Find & Circle','Large picture hunt rows','hunt'),('Number Path','Stepping-stone number trail','path'),('Mini Quiz','Four multiple-choice panels','quiz'),('Picture Groups','Compare picture groups','groups'),('Task Ladder','Four rising challenge steps','ladder'),('Match & Solve','Picture-to-equation matching','match'),('Count & Color','Color-by-number style panels','color'),('Missing Number','Equation puzzle strips','missing'),('Number Bonds','Part-part-whole mats','bond'),('Four Corners','Four large challenge zones','corners'),('Spin & Solve','Spinner-inspired activity wheel','spin'),('Picture Graph','Picture graph and questions','graph'),('Sort & Classify','Sort picture groups','sort'),('Number Detective','Clue cards and solve box','detective'),('Domino Math','Domino-inspired equation tiles','domino'),('Show Your Work','Large wor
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
