"""Figure 2 marker coordinates, not raw recordings. Optional PDF verifier."""
import hashlib
from pathlib import Path

import numpy as np

SOURCE='https://aaltodoc.aalto.fi/server/api/core/bitstreams/475276ab-f408-4ef4-a46f-5528bb8ca63d/content'
DIGEST='887b100a6a015ce50da475b96c6b669acfc053371f881fd20e1f1b0a173ca780'
# Page 4 of Aalto's deposited copy (including the repository cover sheet).
# Positive y is up. The PDF has a 0.1 coordinate scale, divided out below.
MARKERS=[(1232.795, 7181.03),
         (1395.08, 7246.04),
         (1368.03, 7233.7),
         (1248.925, 7098.47),
         (1244.655, 7123.14),
         (1713.005, 7286.85),
         (1873.39, 7364.67),
         (1903.76, 7373.21),
         (2052.76, 7469.54),
         (2230.225, 7549.73),
         (2308.045, 7620.43),
         (2597.505, 7636.57),
         (1162.09, 7091.82),
         (1152.125, 7097.52),
         (1154.5, 7096.57),
         (1014.99, 7070.0),
         (977.978, 7070.95),
         (1003.129, 7076.64),
         (1055.325, 7087.08),
         (1033.495, 7085.66)]


def reference():
    x,y=np.array(MARKERS).T
    return (x-871.688)*1.4/(2848.52-871.688),(y-7037.25)/(7636.57-7037.25)


def centers(page):
    lines=page.get_contents().get_data().decode('latin1').splitlines()
    pts=[]
    for j,line in enumerate(lines):
        if not line.endswith(' m'):continue
        arcs=lines[j+1:j+5]
        if len(arcs)!=4 or not all(row.endswith(' c') for row in arcs):continue
        x,y=map(float,line.split()[:2])
        x2,y2=map(float,arcs[1].split()[-3:-1])
        if 34<x-x2<35 and abs(y-y2)<.1 and 7000<y<7650:
            pts.append((round(.5*(x+x2),3),y))
    assert len(pts)==20
    return pts


def verify(local_pdf):
    # Completely optional. The primary experiment requires neither an
    # Internet connection nor pypdf and never reads any recorded media.
    import pypdf
    path=Path(local_pdf)
    if hashlib.sha256(path.read_bytes()).hexdigest()!=DIGEST:
        raise ValueError('different deposited paper or layout')
    page=pypdf.PdfReader(path).pages[3]
    if centers(page)!=MARKERS:raise ValueError('markers changed')
    print('All twenty vector centres match.')


if __name__=='__main__':
    import sys
    if len(sys.argv)>1:verify(sys.argv[1])
    v,y=reference()
    line=np.polyfit(v,y,1)
    print('slope and intercept',line,'residual sd',np.std(y-np.polyval(line,v),ddof=1))
