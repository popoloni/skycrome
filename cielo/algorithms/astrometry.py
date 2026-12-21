"""Risoluzione astrometrica locale basata sui triangoli stellari."""

import zlib

import numpy as np

from cielo.algorithms.filters import _gauss, _mad, _max_filter, _wave_blur
from cielo.arrays import _luma, _resize_float
from cielo.catalog import _AT_CONES, _AT_NAMES, _AT_PAYLOAD, _AT_TARGETS


def _at_sky(rd):
    a,d=np.deg2rad(np.asarray(rd,float)).T
    return np.array([np.cos(d)*np.cos(a),np.cos(d)*np.sin(a),np.sin(d)]).T


def _at_basis(center):
    a,d=np.deg2rad(center)
    return np.array([[-np.sin(a),np.cos(a),0.],
                     [-np.sin(d)*np.cos(a),-np.sin(d)*np.sin(a),np.cos(d)],
                     _at_sky(center)])


def _at_plane(vectors,center):
    p=vectors@_at_basis(center).T
    return np.rad2deg(p[:,:2]/p[:,2:])*3600.


def _at_shift(center,offset):
    v=np.r_[np.deg2rad(offset/3600.),1.]@_at_basis(center)
    return np.array([np.degrees(np.arctan2(v[1],v[0]))%360.,
                     np.degrees(np.arctan2(v[2],np.hypot(*v[:2])))])


def _at_centroids(rgb):
    """Photometry of compact maxima in the original image, before deconvolution."""
    lum=_luma(rgb)
    h,w=lum.shape
    scale=min(1.,1850./max(w,h))
    dim=(max(1,round(w*scale)),max(1,round(h*scale)))
    sm=_gauss(_resize_float(lum,dim),.86)
    dog=sm-_wave_blur(sm,3)
    y,x=np.where((dog==_max_filter(dog,3))&(dog>max(1.e-9,6.*_mad(dog[::3,::3]))))
    if not len(x):
        return np.empty((0,2))
    order=np.argsort(dog[y,x])[::-1][:1300]
    r=max(3,round(3.2/scale))
    box=np.arange(-r,r+1)
    iy,ix=np.meshgrid(box,box,indexing='ij')
    ring=ix**2+iy**2>=r**2
    pts=[]
    for i in order:
        u=int((x[i]+.5)*w/dim[0])
        v=int((y[i]+.5)*h/dim[1])
        if min(u,v,w-1-u,h-1-v)<r:continue
        tile=lum[v-r:v+r+1,u-r:u+r+1]
        sky=np.median(tile[ring])
        flux=np.maximum(0.,tile-sky)
        flux[ring]=0.
        f=float(flux.sum())
        if f<=0 or f<1.6*float(flux.max()):continue
        dx=float((flux*ix).sum()/f)
        dy=float((flux*iy).sum()/f)
        if dx*dx+dy*dy<(.63*r)**2:
            pts.append((u+dx,v+dy))
        if len(pts)>=650:break
    return np.asarray(pts,float).reshape(-1,2)


def _at_triangles(p,tri):
    """Order vertices by opposite side. Ratios survive scale, rotation and reflection."""
    dist=np.hypot(*(p[:,None,:]-p[None,:,:]).transpose(2,0,1))
    edges=dist[tri[:,[1,2,0]],tri[:,[2,0,1]]]
    order=np.argsort(edges,axis=1)
    row=np.arange(len(tri))[:,None]
    t=tri[row,order]
    s=edges[row,order]
    ratios=s[:,:2]/np.maximum(s[:,2:],1.e-9)
    ok=(ratios[:,0]>.12)&(ratios.sum(axis=1)>1.045)
    return ratios[ok],t[ok]


def _at_votes(q,t,u,j,n,m):
    eps=.0028
    idx=np.argsort(q[:,0])
    lo,hi=np.searchsorted(q[idx,0],[u[:,0]-eps,u[:,0]+eps])
    count=hi-lo
    i=np.repeat(np.arange(len(u)),count)
    k=idx[np.arange(len(i))+np.repeat(hi-np.cumsum(count),count)]
    a=np.abs(q[k,1]-u[i,1])<eps
    key=t[k[a]]*m+j[i[a]]
    return np.bincount(key.ravel(),minlength=n*m).reshape(n,m)


def _at_hypothesis(votes,xy,uv,size):
    # Test widely spaced, highly voted pairs under both parities.
    best=np.argsort(votes.ravel())[::-1][:12]
    i,j=np.unravel_index(best,votes.shape)
    p=xy[:,0]+1j*xy[:,1]
    s=uv[:,0]+1j*uv[:,1]
    a,b=np.triu_indices(len(i),1)
    ok=(abs(p[i[a]]-p[i[b]])>.13*max(size))&(j[a]!=j[b])
    a,b=a[ok],b[ok]
    winner=None
    support=5
    for sign in [1,-1]:
        z=p if sign==1 else p.conjugate()
        scale=(s[j[b]]-s[j[a]])/(z[i[b]]-z[i[a]])
        off=s[j[a]]-scale*z[i[a]]
        keep=(abs(off)<3.6*3600)&(abs(scale)*max(size)>1200)&(abs(scale)*max(size)<33000)
        if not keep.any():continue
        off,scale=off[keep],scale[keep]
        mapped=scale[:,None]*z[None,:]+off[:,None]
        err=np.min(np.abs(mapped[:,:,None]-s),axis=2)/np.abs(scale[:,None])
        scores=(err<max(2.6,.0023*max(size))).sum(axis=1)
        k=scores.argmax()
        if scores[k]>support:
            support=int(scores[k])
            c=scale[k]
            winner=np.array([[c.real,c.imag],[-sign*c.imag,sign*c.real],
                             [off[k].real,off[k].imag]])
    return winner


def _at_pairs(xy,pred,tol):
    # Each observed star and each catalogue star may be assigned only once.
    available=[]
    for pos in range(0,len(pred),96):
        p=pred[pos:pos+96]
        d2=(p[:,0,None]-xy[:,0])**2+(p[:,1,None]-xy[:,1])**2
        k=d2.argmin(axis=1)
        d=d2[np.arange(len(k)),k]
        available.extend((d[a],k[a],pos+a) for a in np.flatnonzero(d<tol*tol))
    used=set()
    pairs=[]
    for d,i,j in sorted(available):
        if i not in used:
            used.add(i)
            pairs.append((i,j))
    return np.asarray(pairs,int).reshape(-1,2).T


def _at_refine(xy,center,mat,vec,stars,size,n):
    # Freeze a validation set independent of the triangle search. The catalogue
    # row number refers to the brightness-sorted cone. Do not fit on check stars.
    check=(np.arange(len(vec))>=n)&(stars[:,2].astype(int)%4==0)
    side=max(size)
    for it in range(6):
        uv=_at_plane(vec,center)
        pred=(uv-mat[2])@np.linalg.inv(mat[:2])
        tol=max(2.,side*[.0038,.0018,.001,.00075,.00065,.00065][it])
        i,j=_at_pairs(xy,pred,tol)
        train=~check[j]
        if train.sum()<9:return
        x=xy[i[train]]
        if np.min(np.ptp(x,axis=0)/size)<.31:return
        design=np.column_stack([x,np.ones(len(x))])
        fit=np.linalg.lstsq(design,uv[j[train]],rcond=None)[0]
        sv=np.linalg.svd(fit[:2],compute_uv=False)
        if sv[0]>1.04*sv[1] or sv[1]<.04:return
        center=_at_shift(center,fit[2])
        mat=np.vstack([fit[:2],np.zeros(2)])
    pred=_at_plane(vec,center)@np.linalg.inv(mat[:2])
    i,j=_at_pairs(xy,pred,max(2.,side*.00065))
    e=np.linalg.norm(xy[i]-pred[j],axis=1)
    val=check[j]
    if val.sum()<3 or len(e)<13 or (~val).sum()<9:return
    def rms(v):return float(np.sqrt(np.mean(v**2)))
    if rms(e[val])>max(1.35,.0005*side) or rms(e)>max(1.,.0004*side):return
    cd=mat[:2].T/3600.
    scale=float(3600*np.sqrt(abs(np.linalg.det(cd))))
    mid=(np.array(size)-1.)/2.
    wcs=dict(CTYPE1='RA---TAN',CTYPE2='DEC--TAN',CUNIT1='deg',CUNIT2='deg',RADESYS='ICRS',
             CRPIX1=float(mid[0]+1),CRPIX2=float(mid[1]+1),
             CRVAL1=float(center[0]),CRVAL2=float(center[1]),
             CD1_1=float(cd[0,0]),CD1_2=float(cd[0,1]),CD2_1=float(cd[1,0]),CD2_2=float(cd[1,1]))
    def objects():
        names=list(_AT_TARGETS)
        v=_at_sky([_AT_TARGETS[k][:2] for k in names])
        pos=_at_plane(v,center)@np.linalg.inv(mat[:2])+mid
        for key,(x,y),dot in zip(names,pos,v@_at_sky(center)):
            if dot>.98 and 0<=x<size[0] and 0<=y<size[1]:
                yield dict(name=key,type='ngc' if key.startswith(('M','NGC')) else 'ic',
                           x=float(x),y=float(y))
    obj=list(objects())
    # Prefer extended systems over their small companions. All object
    # positions are projections of catalogued centres, not flux measurements.
    def score(o):
        key=o['name']
        dist=np.hypot(o['x']-mid[0],o['y']-mid[1])/min(size)
        extent=min(180,max(3,_AT_TARGETS[key][3]))
        return dist-.12*np.log(extent)-(.25 if key=='IC2177' else 0.)
    obj.sort(key=score)
    target=obj[0]['name'] if obj else None
    matches=[]
    for a,b,err,test in zip(i,j,e,val):
        x,y=xy[a]+mid
        ra,de,ident=stars[b]
        name=_AT_NAMES.get(str(int(ident)))
        if name:obj.append(dict(name=name,type='star',x=float(x),y=float(y)))
        matches.append(dict(id=int(ident),x=float(x),y=float(y),ra_deg=float(ra),dec_deg=float(de),
                            residual_px=float(err),check=bool(test)))
    north=np.linalg.solve(cd,[0.,1.])
    return dict(status='solved',catalogue='AT-HYG 3.2 / OpenNGC',epoch=2026.9,
                ra_deg=wcs['CRVAL1'],dec_deg=wcs['CRVAL2'],arcsec_per_pixel=scale,
                target=target,working_size=list(size),matches=len(i),check_count=int(val.sum()),
                rms_px=rms(e),check_rms_px=rms(e[val]),north_deg_clockwise_from_up=float(
                np.degrees(np.arctan2(north[0],-north[1]))%360.),wcs=wcs,objects=obj,
                catalogue_status='local',pairs=matches)


def solve_field(rgb,progress=print):
    """Offline plate solving in the bundled atlas. No file name, headers or network."""
    import itertools,base64
    progress('Ricerca dei centri stellari sullo stack…')
    h,w=rgb.shape[:2]
    size=(w,h)
    xy=_at_centroids(rgb)-(np.array(size)-1.)/2.
    failed=dict(status='unsolved',detected=len(xy),working_size=[w,h])
    if len(xy)<15:return failed
    raw=zlib.decompress(base64.b64decode(_AT_PAYLOAD))
    stars=np.frombuffer(raw,'<i4').reshape(-1,3).astype(float)
    stars[:,:2]/=1.e6
    vec=_at_sky(stars[:,:2])
    progress('Confronto con %d campi del catalogo locale…'%len(_AT_CONES))
    n,m=min(17,len(xy)),25
    def tris(k):return np.array(list(itertools.combinations(range(k),3)))
    q,t=_at_triangles(xy[:n],tris(n))
    if not len(t):return failed
    comb=tris(m)
    shortlist=[]
    for name in _AT_CONES:
        center=np.array(_AT_TARGETS[name][:2])
        dots=np.sum(vec*_at_sky(center),axis=1)
        ids=np.flatnonzero(dots>np.cos(np.deg2rad(2.25)))[:m]
        if len(ids)<m:continue
        uv=_at_plane(vec[ids],center)
        u,j=_at_triangles(uv,comb)
        votes=_at_votes(q,t,u,j,n,m)
        score=int(np.sort(votes.max(axis=1))[-6:].sum())
        if score>=30:shortlist.append((score,name,votes,uv))
    for score,name,votes,uv in sorted(shortlist,reverse=True)[:12]:
        mat=_at_hypothesis(votes,xy[:n],uv,size)
        if mat is None:continue
        center=np.array(_AT_TARGETS[name][:2])
        dots=np.sum(vec*_at_sky(center),axis=1)
        ids=np.flatnonzero(dots>np.cos(np.deg2rad(4.5)))
        # Retain exactly the search stars at the beginning of the new cone.
        front=np.flatnonzero(dots>np.cos(np.deg2rad(2.25)))[:m]
        ids=np.r_[front,ids[~np.isin(ids,front)]][:900]
        sol=_at_refine(xy,center,mat,vec[ids],stars[ids],size,m)
        if sol is not None:
            sol.update(detected=len(xy),atlas_seed=name)
            progress('Campo risolto · %s · %d stelle · %.3f″/px'%(
                sol['target'] or 'coordinate',sol['matches'],sol['arcsec_per_pixel']))
            return sol
    return failed


def _at_try(rgb,progress):
    try:
        sol=solve_field(rgb,progress)
    except (ValueError,ArithmeticError,np.linalg.LinAlgError,MemoryError) as err:
        progress('Risoluzione locale non riuscita · '+str(err))
        sol=dict(status='unsolved')
    if sol['status']!='solved':
        progress('Nessuna corrispondenza affidabile nel catalogo locale.')
    return sol
