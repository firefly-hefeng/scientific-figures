"""Local capability inventory. Never install packages or load project startup files."""
import importlib.util,shutil,sys,json,os
from pathlib import Path
from r_plots import rscript
def inventory():
    packages='numpy scipy matplotlib seaborn plotnine scanpy anndata squidpy lifelines networkx igraph skimage PIL cv2 openslide napari colorspacious pymupdf lxml reportlab'.split()
    found={name:bool(importlib.util.find_spec(name)) for name in packages}
    apps={cmd:shutil.which(cmd) for cmd in ['inkscape','drawio','qupath','cytoscape','pdftoppm','xelatex']}
    try:apps['Rscript']=str(rscript(None))
    except ValueError:apps['Rscript']=None
    if os.name=='nt':
        base=Path(os.environ.get('ProgramFiles','C:/Program Files'))
        for k,pat in [('inkscape','Inkscape/bin/inkscape.exe'),('illustrator','Adobe/Adobe Illustrator */Support Files/Contents/Windows/Illustrator.exe'),('qupath','QuPath*/QuPath*.exe')]:
            apps[k]=apps.get(k) or next((str(p) for p in base.glob(pat)),None)
    return dict(python=sys.executable,discoverable=found,executables=apps)
if __name__=='__main__':print(json.dumps(inventory(),ensure_ascii=False,indent=2))
