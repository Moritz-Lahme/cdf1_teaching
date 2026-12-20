"""ClayWave alternating passes, Rhino 8 Python 3. Steps 0 to 1000.
Use the blue trapezoid on the built-in panel. Clay and moving blade are Breps.
This is a visual sequence, not a CNC program or collision simulation.
"""
import math
import bisect
import Rhino
import Rhino.Geometry as rg
from System.Collections.Generic import List

Paths, Cutters, Clay, Info = [], [], [], []
frames_by_row = []
ball_rails = []
doc = Rhino.RhinoDoc.ActiveDoc
tol = doc.ModelAbsoluteTolerance if doc else 0.01
angle_tol = doc.ModelAngleToleranceRadians if doc else math.radians(1)
P = rg.Point3d


def net(kind, values):
    result = List[kind]()
    for value in values:
        result.Add(value)
    return result


def solid(b):
    if b is None or not b.IsValid or not b.IsSolid:
        raise ValueError("A closed solid could not be made. Check thickness or curvature.")
    if b.SolidOrientation == rg.BrepSolidOrientation.Inward:
        b.Flip()
    return b


def make_panel(base, rise, thick):
    if base is None:
        sx = float(SizeX if SizeX is not None else 370)
        sy = float(SizeY if SizeY is not None else 500)
        if min(sx,sy) <= 10*tol:
            raise ValueError("Increase SizeX and SizeY above model tolerance.")
        Info.append("Panel plan %g x %g. Thickness %g." % (sx,sy,thick))
        # Alternating corner heights give a bilinear saddle.
        s = rg.NurbsSurface.CreateFromCorners(
            P(0, 0, thick + rise), P(sx, 0, thick - rise),
            P(sx, sy, thick + rise), P(0, sy, thick - rise))
        b = s.ToBrep()
        if rise == 0:
            stock = rg.Brep.CreateFromBox(rg.BoundingBox(P(0, 0, 0), P(sx, sy, thick)))
            return b, solid(stock)
    elif isinstance(base, rg.BrepFace):
        b = base.DuplicateFace(False)
    elif isinstance(base, rg.Surface):
        b = base.ToBrep()
    else:
        b = base
    if base is not None:
        Info.append("BaseSurface supplies the size. SizeX and SizeY ignored.")
    if not isinstance(b, rg.Brep) or not b.IsValid or b.Faces.Count != 1:
        raise ValueError("Set one face only, or clear BaseSurface for the demo.")
    stock = rg.Brep.CreateFromOffsetFace(b.Faces[0], -thick, tol, False, True)
    return b, solid(stock)


def cumulative(points):
    d = [0.0]
    for a, b in zip(points, points[1:]):
        d.append(d[-1] + a.DistanceTo(b))
    return d


def fraction_at(d, target):
    # Approximate arc length by a shared chord table for each V section.
    if target > d[-1] or d[-1] <= tol:
        return None
    j = max(1, bisect.bisect_left(d, target))
    part = (target - d[j-1]) / max(1e-12, d[j] - d[j-1])
    return (j - 1 + part) / (len(d) - 1)


def profile_data(crv):
    if crv is None:
        return None
    if not isinstance(crv, rg.Curve) or not crv.IsValid:
        raise ValueError("Tools needs one valid Rhino curve.")
    c = crv.DuplicateCurve()
    if not c.IsClosed:
        # A V or U drawn from rim to rim gets a straight lid.
        joined = rg.PolyCurve()
        if not joined.Append(c) or not joined.Append(rg.LineCurve(c.PointAtEnd, c.PointAtStart)):
            raise ValueError("Close the profile in Rhino.")
        c = joined
    if not c.IsClosed or not c.IsPlanar(tol):
        raise ValueError("Draw a flat section in Front, Right or Top.")
    if rg.Intersect.Intersection.CurveSelf(c, tol).Count:
        raise ValueError("Tool outline crosses itself. Use a simple section.")
    b = c.GetBoundingBox(True)
    dx, dy, dz = b.Max.X-b.Min.X, b.Max.Y-b.Min.Y, b.Max.Z-b.Min.Z
    V = rg.Vector3d
    if dy <= tol:
        plane = rg.Plane(P(b.Center.X,b.Center.Y,b.Min.Z), V.XAxis, V.ZAxis)
        width, height = dx, dz
    elif dx <= tol:
        plane = rg.Plane(P(b.Center.X,b.Center.Y,b.Min.Z), V.YAxis, V.ZAxis)
        width, height = dy, dz
    elif dz <= tol:
        plane = rg.Plane(P(b.Center.X,b.Min.Y,b.Center.Z), V.XAxis, V.YAxis)
        width, height = dx, dy
    else:
        raise ValueError("Align the curve with World Front, Right or Top.")
    if min(width,height) < 5*tol:
        raise ValueError("Profile is too thin. Draw a V, U or closed outline.")
    return c.ToNurbsCurve(), plane, width, height


def section_frames(points, normals, tips):
    # Width runs across the path. Height follows the local panel normal.
    frames = []
    for k, (p, z) in enumerate(zip(tips,normals)):
        along = points[min(k+1,len(points)-1)] - points[max(k-1,0)]
        across = rg.Vector3d.CrossProduct(z,along)
        if not across.Unitize():
            raise ValueError("Unstable profile frame. Check surface direction.")
        frames.append(rg.Plane(p,across,z))
    return frames


def generate(face, count, spacing, n, radius, custom=False):
    du, dv = face.Domain(0), face.Domain(1)
    columns = []
    for k in range(n + 1):
        u = du.ParameterAt(k / float(n))
        distances = cumulative([face.PointAt(u, dv.ParameterAt(j / 48.0))
                                for j in range(49)])
        columns.append((u, distances))
    width = min(d[-1] for u, d in columns)
    margin = (width - (count - 1) * spacing) / 2.0
    if margin <= radius + tol:
        raise ValueError("Rows too wide. Increase panel width above %g or reduce Rows or RowSpacing." % ((count-1)*spacing+2*(radius+tol)))
    if spacing <= 2 * radius:
        Info.append("Adjacent tool sweeps can overlap.")
    for row in range(count):
        points, normals = [], []
        for u, table in columns:
            f = fraction_at(table, margin + row * spacing)
            if f is None:
                break
            v = dv.ParameterAt(f)
            if face.IsPointOnFace(u, v) == rg.PointFaceRelation.Exterior:
                break
            normal = face.NormalAt(u, v)
            if face.OrientationIsReversed:
                normal.Reverse()
            if NormalSign < 0:
                normal.Reverse()
            if not normal.Unitize():
                break
            points.append(face.PointAt(u, v))
            normals.append(normal)
        if len(points) != n + 1:
            Info.append("Skipped row %d at trim or singularity." % (row+1))
            continue
        d = cumulative(points)
        if d[-1] <= tol:
            Info.append("Skipped zero-length row %d." % (row+1))
            continue
        if row == 0 and d[-1] / n > Wavelength / 8.0:
            Info.append("Increase Samples for smoother waves.")
        tips, centres = [], []
        for pt, normal, length in zip(points, normals, d):
            x = length / d[-1]
            # Option B. Same amplitude envelope on either side of the midpoint.
            # Explicit zeros avoid residual depth from sin(pi).
            fade = 0.0 if x <= 0.0 or x >= 1.0 else math.sin(math.pi*x)**FadeExp
            wave = 0.5 + 0.5 * math.sin(2*math.pi*length/Wavelength + row*math.pi)
            depth = fade * (CutDepth + MaxAmp * wave)
            tip = pt - normal * depth
            tips.append(tip)
            centres.append(tip + normal * radius)
        # Direction now changes traversal only.
        if Direction < 0:
            tips.reverse()
            centres.reverse()
        rail = rg.Curve.CreateInterpolatedCurve(net(P, tips), 3)
        if rail is None or not rail.IsValid:
            Info.append("Invalid curve on row %d." % (row+1))
            continue
        if custom:
            # Preserve left/right orientation of asymmetric profiles.
            frames_by_row.append(section_frames(points,normals,tips[::-1] if Direction < 0 else tips))
        else:
            axis = rg.Curve.CreateInterpolatedCurve(net(P, centres), 3)
            if axis is None or not axis.IsValid:
                Info.append("Invalid ball rail on row %d." % (row+1))
                continue
            ball_rails.append(axis)
        Paths.append(rail)


def shaped_panel(sx,sy,rise,thick,rows,spacing,n,wavelength,amp,base,exponent,tip,rim,height,travel,reverse):
    """Construct a closed Brep with cubic longitudinal rails and sharp profile folds."""
    half=tip/2
    slope=(rim-tip)/(2*height)
    if base+amp>=min(height,thick):
        raise ValueError("Increase tool height and clay thickness above maximum depth.")
    # Uniform clamped cubic control stations. Each rail uses the same knot vector.
    n=max(48,2*n)
    def stations(n):
        knots=[0.,0.]+[i/float(n) for i in range(n+1)]+[1.,1.]
        return knots,[sum(knots[i:i+3])/3 for i in range(n+3)]
    def point(u,v,d):
        a,b=1-2*u,1-2*v
        nx,ny=2*rise*b/sx,2*rise*a/sy
        f=d/math.sqrt(1+nx*nx+ny*ny)
        return P(sx*u-f*nx,sy*v-f*ny,thick+rise*a*b-f)
    ku,us=stations(n)
    widths=[math.hypot(sy,2*rise*(1-2*u)) for u in us]
    sections=[[(0.,0.)] for _ in us]
    for j,y in enumerate(rows):
        pts=[point(u,y/w,0) for u,w in zip(us,widths)]
        distances=cumulative(pts)
        for i,(s,w) in enumerate(zip(distances,widths)):
            x=s/distances[-1]
            fade=0.0 if i in (0,len(us)-1) else math.sin(math.pi*x)**exponent
            depth=fade*(base+amp*(0.5+0.5*math.sin(2*math.pi*s/wavelength+j*math.pi)))
            if j==len(rows)-1 and travel<1.0:
                t=1-us[i] if reverse else us[i]
                # Display a short advancing edge behind the tool. At full
                # travel the result is identical to the static panel.
                fraction=max(0.,min(1.,(travel-t)/max(1.0/n,0.008)))
                depth*=fraction*fraction*(3-2*fraction)
            # Tiny flat runout keeps the rim rails distinct at zero depth.
            outer=half+max(0.005,slope*depth)
            if y-outer<=sections[i][-1][0]*w+0.001 or y+outer>=w:
                raise ValueError("Grooves touch or overlap. Use the Boolean mode.")
            sections[i].append(((y-outer)/w,0.))
            sections[i].append(((y-half)/w,depth))
            if tip>0:sections[i].append(((y+half)/w,depth))
            sections[i].append(((y+outer)/w,0.))
    for section in sections:section.append((1.,0.))
    top=rg.NurbsSurface.Create(3,False,4,2,len(us),len(sections[0]))
    for i,k in enumerate(ku):top.KnotsU[i]=k
    for j,(v,_) in enumerate(sections[0]):top.KnotsV[j]=v
    for i,u in enumerate(us):
        for j,(v,d) in enumerate(sections[i]):
            top.Points.SetPoint(i,j,point(u,v,d))
    kb,vs=stations(32)
    bottom=rg.NurbsSurface.Create(3,False,4,4,len(vs),len(vs))
    for i,k in enumerate(kb):
        bottom.KnotsU[i]=k
        bottom.KnotsV[i]=k
    for i,u in enumerate(vs):
        for j,v in enumerate(vs):bottom.Points.SetPoint(i,j,point(u,v,thick))
    b=rg.Brep.CreateFromSurface(top)
    q=rg.Brep.CreateFromSurface(bottom)
    q.Flip()
    b.Append(q)
    for i in range(4):
        if b.Faces.AddRuledFace(b.Edges[i],True,b.Edges[i+4],True) is None:
            raise ValueError("Side wall construction failed.")
    if not b.IsValid or not b.IsSolid:raise ValueError("Closed Brep check failed.")
    return b


def run():
    radius, thick = float(Radius), float(Thickness)
    count, n = int(Rows), int(Samples)
    if min(radius, thick, RowSpacing, Wavelength, FadeExp) <= 0 or n < 4:
        raise ValueError("Check positive dimensions and Samples.")
    if CutDepth + MaxAmp >= thick:
        Info.append("Depth reaches the back of the panel.")
    data = profile_data(Tools)
    if data:
        radius = data[2]/2
        Info.append("Custom section %g x %g. Radius ignored." % data[2:])
        if CutDepth + MaxAmp >= data[3]:
            Info.append("Profile may cut a tunnel. Increase height or reduce depth.")
    elif CutDepth + MaxAmp >= 2*radius:
        Info.append("Deep sweeps may form tunnels. Reduce depth or amplitude.")
    if NormalSign < 0:
        Info.append("Reversed tool side. Check overlap with the clay.")
    panel, stock = make_panel(BaseSurface, float(Saddle), thick)
    Clay.append(stock)
    generate(panel.Faces[0], count, float(RowSpacing), n, radius, data is not None)
    progress=max(0.,min(1.,float(Steps)/1000.))
    stage=progress*count
    active=min(count-1,int(stage))
    local=stage-active
    travel=min(1.,local/0.90)
    transfer=max(0.,(local-0.90)/0.10)
    reverse=bool(active%2) != (Direction<0)
    limit=active+1
    for j in range(1,len(Paths),2):Paths[j].Reverse()

    # Direct folded NURBS panel for the blue symmetric V or trapezoid.
    if BaseSurface is None and data and limit and NormalSign>=0 and len(Paths)==count:
        try:
            ok,poly=Tools.TryGetPolyline()
            if not ok: raise ValueError("Non-polyline tool.")
            coords=[]
            for pt in poly:
                vec=pt-data[1].Origin
                coords.append((rg.Vector3d.Multiply(vec,data[1].XAxis),
                               rg.Vector3d.Multiply(vec,data[1].YAxis)))
            if len(coords)>1 and coords[0]==coords[-1]:coords.pop()
            low=sorted(a for a,h in coords if abs(h)<1e-6)
            high=sorted(a for a,h in coords if abs(h-data[3])<1e-6)
            if (len(low) not in (1,2) or len(high)!=2 or len(low)+2!=len(coords)
                or abs(sum(low))+abs(sum(high))>1e-6 or high[-1]<=low[-1]):
                raise ValueError("Tool requires swept subtraction.")
            tip=low[-1]-low[0]
            rim=high[-1]-high[0]
            sx,sy=float(SizeX),float(SizeY)
            margin=(sy-(count-1)*float(RowSpacing))/2
            rows=[margin+j*float(RowSpacing) for j in range(limit)]
            result=solid(shaped_panel(sx,sy,float(Saddle),thick,rows,float(RowSpacing),n,
                         float(Wavelength),float(MaxAmp),float(CutDepth),float(FadeExp),
                         tip,rim,float(data[3]),travel,reverse))
            # Give Rhino separate faces at sharp folds when supported.
            try:
                split=result.DuplicateBrep()
                split.Faces.SplitKinkyFaces()
                if split.IsValid and split.IsSolid:
                    result=solid(split)
            except Exception:
                pass
            Clay[:]=[result]
            Info.insert(0,"BREP | row %d of %d | %s | %.0f%%" % (limit,count,
                         "reverse" if reverse else "forward",100*travel))
        except Exception as err:
            raise ValueError("Panel construction failed. "+str(err))
    else:
        raise ValueError("Use the built-in panel, NormalSign 1 and the blue tool.")
    # Interpolate the section plane through the cut and across the return.
    if progress==1.0:return
    try:
        pos=(1.-travel if reverse else travel)*n
        k=min(n-1,int(pos))
        a,b=frames_by_row[active][k:k+2]
        f=pos-k
        lift=0.
        if transfer>0:
            a=frames_by_row[active][0 if reverse else n]
            b=frames_by_row[active+1][0 if reverse else n] if active+1<count else a
            f=transfer*transfer*(3.-2*transfer)
            lift=20*(math.sin(math.pi*transfer) if active+1<count else f)
        origin=a.Origin+(b.Origin-a.Origin)*f
        up=a.YAxis*(1.-f)+b.YAxis*f
        across=a.XAxis*(1.-f)+b.XAxis*f
        target=rg.Plane(origin+up*lift,across,up)
        outline=Tools.DuplicateCurve()
        outline.Transform(rg.Transform.PlaneToPlane(data[1],target))
        vector=target.ZAxis*(2.0 if reverse else -2.0)
        blade=rg.Surface.CreateExtrusion(outline,vector).ToBrep()
        blade.Faces.SplitKinkyFaces()
        Cutters.append(solid(blade.CapPlanarHoles(tol)))
    except Exception as err:
        Info.append("Tool preview unavailable. "+str(err))

try:
    run()
except Exception as error:
    Info.insert(0,"ERROR  "+str(error))
