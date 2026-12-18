"""Anthropometric hand chains. Geometry in mm; world coordinates in mm."""
import numpy as np

LENGTHS=np.array([[38,30,22],[43,25,18],[46,28,19],[43,27,18],[35,21,16.]])
RAD=np.array([5.8,5.15,5.15,4.95,4.5])
LP=np.array([[19,-62,-39],[30,-46,18],[10,-48,21],[-10,-50,20],[-29,-51,16.]])
RP=np.array([[14,71,48],[17,45,60],[0,34,62],[-17,24,58],[-34,11,47.]])
RP[:,0]-=6
REST=np.array([[45,27,39],[24,-2,31],[0,-14,32],[-23,-23,32],[-44,-30,31.]])
LREST=np.array([[9,8,-26],[29,10,23],[9,5,23],[-11,1,25],[-30,-8,27.]])
def unit(x,eps=1e-10):
    return x/np.maximum(np.linalg.norm(x,axis=-1,keepdims=True),eps)

def chain(root,tip,lengths,pole,ratio=.65):
    # Coupled distal flexion, exact link lengths even at full extension.
    A,B,C=lengths
    angles=np.linspace(0,2.18,16384)
    reach=np.abs(A+B*np.exp(1j*angles)+C*np.exp(1j*angles*(1+ratio)))
    v=tip-root
    d=np.linalg.norm(v,axis=-1)
    flex=np.interp(d,reach[::-1],angles[::-1])
    axis=unit(v)
    bend=unit(pole-axis*(axis*pole).sum(axis=-1,keepdims=True))
    initial=np.angle(A+B*np.exp(1j*flex)+C*np.exp(1j*flex*(1+ratio)))
    def rot(a):return np.cos(a)[...,None]*axis+np.sin(a)[...,None]*bend
    p=root+A*rot(initial)
    q=p+B*rot(initial-flex)
    end=q+C*rot(initial-(1+ratio)*flex)
    return np.stack([root,p,q,end],axis=-2)

def palms_local(center,rock):
    """Root coordinates including wrist and independent thumb MCP."""
    from scipy.spatial.transform import Rotation
    wrist=np.array([[-3,-103,-47],[-67,99,80]])
    base=np.concatenate([wrist[:,None],np.stack((LP,RP))],axis=1)
    R=Rotation.from_rotvec(np.deg2rad(rock.reshape(-1,3))).as_matrix().reshape(-1,2,3,3)
    return (base@np.swapaxes(R,-1,-2))+center[:,:,None,:]

def solve(center,tips,rock):
    """Center (frames,2,3), tip center coordinates (frames,2,5,3)."""
    n=len(center)
    out=np.empty((n,2,21,3))
    origins=palms_local(center,rock)
    for h in range(2):
        out[:,h,0]=origins[:,h,0]
        for f in range(5):
            root=origins[:,h,f+1]
            pole=([.12,.0,1.] if not h else [.50,-.44,.95]) if f else ([.6,.2,-.6] if not h else [.8,.2,.35])
            if f:
                direction=unit(tips[:,h,f]-root)
                pole=np.cross(direction,[.94,.34,.05]) if h else np.cross([1.,.0,0.],direction)
                if not h:
                    # Maintain room over the fretboard for folded fingers at the neck heel.
                    bias=np.clip((root[:,0]-tips[:,h,f,0]-4.)*.013,-.04,.27)
                    if f in (1,2,3,4):
                        # Roll the knuckle towards the outside of a closely spaced pair.
                        xy=tips[:,0,:,0]
                        delta=np.zeros(len(xy))
                        if f<=3:
                            delta+=.047*np.clip((17.-(xy[:,f]-xy[:,f+1]))/6.,0.,1.)
                        if f>=2:
                            delta-=.047*np.clip((17.-(xy[:,f-1]-xy[:,f]))/6.,0.,1.)
                        if f==3:
                            delta+=.097*np.clip((19.-(xy[:,3]-xy[:,4]))/7.,0.,1.)
                        if f==4:
                            delta-=.175*np.clip((19.-(xy[:,3]-xy[:,4]))/7.,0.,1.)
                        bias+=delta
                    pole=unit(pole)+np.cross(direction,unit(pole))*bias[:,None]
            out[:,h,1+4*f:5+4*f]=chain(root,tips[:,h,f],LENGTHS[f],np.array(pole),.64 if f else .52)
    return out


def arms(joints):
    wrist=joints[:,:,0]
    base=np.broadcast_to([[575,-304,-299],[-142,309,132]],wrist.shape)
    pole=np.array([[.55,-1.,-.14],[-.4,.56,.65]])
    axis=unit(base-wrist)
    d=np.linalg.norm(base-wrist,axis=-1,keepdims=True)
    assert d.max()<556 and d.min()>48
    off=(254**2-302**2+d*d)/(2*d)
    cross=unit(pole-axis*(axis*pole).sum(-1,keepdims=True))
    elbow=wrist+axis*off+np.sqrt(254**2-off**2)*cross
    return elbow,base

def save_pose(path,j):
    arm,base=arms(j)
    np.savez_compressed(path,joints=j,elbow=arm,shoulder=base)
