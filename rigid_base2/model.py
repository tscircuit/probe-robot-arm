import hashlib,json,pathlib,math
import cadquery as cq
from rigid_base import model as parent
from rigid_base.model import ROOT,parameters,profiles,box,cyl,annulus,union,holes,polar,overlap,V

def cage(p,lay):
    dt=p['deck_top_mm'];bottom=dt+6;top=lay['z_origin']+9;grid_bottom=lay['z_origin']-145
    radius=p['deck_radius_mm'];inner=radius-5;scale=radius/148
    flange=p.get('cage_flange_overhang_mm',7)
    supported_rear=p.get('cage_self_supporting_rear',False)
    s=annulus(radius,inner,top-bottom,bottom)
    def peaked_window(radial_start,depth,half_width,lo,hi,angle):
        w=half_width
        cut=cq.Workplane('YZ',origin=(radial_start,0,0)).polyline([(-w,lo),(w,lo),(w,hi-w),(0,hi),(-w,hi-w)]).close().extrude(depth).val()
        return cut.rotate((0,0,0),(0,0,1),angle)
    # The underside grows inward one mm per mm of height.
    for z in [224,top-6]:
        ramp=cyl(radius,flange,(0,0,z-flange)).cut(cq.Solid.makeCone(inner,inner-flange,flange,V(0,0,z-flange),V(0,0,1)))
        s=s.fuse(annulus(radius,inner-flange,6,z),ramp)
    # Omit the four columns formerly clipped to slivers by the radial ports.
    for angle in [60,90,120,240,270,300]:
        for lo,hi in [(76,210),(230,364)]:s=s.cut(peaked_window(radius-28,50,27*scale,lo,hi,angle))
    for angle in [0,180]:s=s.cut(peaked_window(radius-53,75,90*scale,76,364,angle))
    foot=parent.linked_foot(p,dt,6).fuse(annulus(radius,radius-16,6,dt),box(206,20,6,(0,-45,dt+3)))
    plate=box(206,6,top-grid_bottom,(0,-45,(top+grid_bottom)/2))
    # On the compact grid, carry its outermost millimetre down to the foot.
    post_width=13 if supported_rear else 12
    uprights=[box(post_width,6,grid_bottom-bottom,(sign*(90+post_width/2),-45,(bottom+grid_bottom)/2))
              for sign in [-1,1]]
    for sign in [-1,1]:
        uprights.append(cq.Workplane('XZ',origin=(0,-42,0)).polyline([(0,grid_bottom),(sign*102,grid_bottom-102),(sign*102,grid_bottom)]).close().extrude(6).val())
    # Aim the compact cage's webs at the solid posts between the rear windows.
    web_angle=math.atan2(24,92)
    window_back=82
    if supported_rear:
        anchor=math.radians(15)  # Halfway between adjacent 30-degree window centers.
        dx=62-radius*math.sin(anchor)
        dy=radius*math.cos(anchor)-48
        web_angle=math.atan2(dx,dy)
        window_back=math.hypot(dx,dy)-12
    window_front=12
    half_span=(window_back-window_front)/2
    peak_y=-(window_back+window_front)/2
    for sign in [-1,1]:
        angle=-sign*math.degrees(web_angle)
        def place(part):return part.rotate((0,0,0),(0,0,1),angle).translate((sign*62,-48,0))
        web=box(6,102,top-bottom,(0,-49,(top+bottom)/2))
        for lo,hi in [(82,204),(244,360)]:
            opening=[(-window_back,lo),(-window_front,lo),(-window_front,hi-half_span),
                     (peak_y,hi),(-window_back,hi-half_span)]
            web=web.cut(cq.Workplane('YZ',origin=(-4,0,0)).polyline(opening).close().extrude(8).val())
        uprights.append(place(web).intersect(cyl(radius,top-bottom,(0,0,bottom))))
        foot=foot.fuse(place(box(16,102,6,(0,-49,dt+3))).intersect(cyl(radius,6,(0,0,dt))))
    # Transverse rear diaphragm transfers lateral shear between both rear webs
    # and the cylindrical wall. Peaked apertures keep the upright print open.
    rear_y=-104*scale
    rear=box(220,6,top-bottom,(0,rear_y,(top+bottom)/2))
    half_window=31*scale
    for x in [-46*scale,46*scale]:
        for lo,hi in [(82,204),(244,360)]:
            cut=cq.Workplane('XZ',origin=(x,rear_y+4,0)).polyline([(-half_window,lo),(half_window,lo),(half_window,hi-half_window),(0,hi),(-half_window,hi-half_window)]).close().extrude(8).val()
            rear=rear.cut(cut)
    uprights.append(rear.intersect(cyl(radius,top-bottom,(0,0,bottom))))
    foot=foot.fuse(box(220,16,6,(0,rear_y,dt+3)).intersect(cyl(radius,6,(0,0,dt))))
    s=union([s,foot,plate]+uprights)
    bore_radius=1.7
    tangent=bore_radius/math.sqrt(2)
    for a in lay['z_actuator']['grid_x']:
        for b in lay['z_actuator']['grid_y']:
            z=lay['z_origin']-a
            if supported_rear:
                # A 45-degree roof tangent to the clearance circle preserves the full M3 bore.
                bore=(cq.Workplane('XZ',origin=(-b,-41,z)).moveTo(-tangent,tangent)
                      .threePointArc((0,-bore_radius),(tangent,tangent)).lineTo(0,2*tangent)
                      .close().extrude(8).val())
            else:
                bore=cyl(bore_radius,8,(-b,-49,z),(0,1,0))
            s=s.cut(bore)
    for x,y in p['support_mounts_mm']+[[0,-p['strut_bolt_radius_mm']]]:
        s=s.cut(cyl(2.2,8,(x,y,dt-1)),cyl(4.1,30,(x,y,dt+6)))
    for i in range(6):
        x,y=polar(p['ring_bolt_radius_mm'],math.radians(p['ring_bolt_phase_deg']+60*i));s=s.cut(cyl(5.5,30,(x,y,dt-1)))
    return s.clean()

def build(p=None):
    p=p or parameters();base,info=parent.build(p)
    key=hashlib.sha256(json.dumps(p,sort_keys=True).encode()+b''.join((ROOT/n).read_bytes() for n in ['rigid_base2/model.py','rigid_base/model.py','rigid_base/front_frame.py','rigid_base/frame_struts.py','rigid_base/parameters.json'])).hexdigest()[:20]
    cache=ROOT/'cache'/('rigid2-'+key)
    if (cache/'complete').exists():
        parts=json.loads((cache/'parts.json').read_text())
        for i,a in enumerate(parts):a['shape']=cq.Shape.importBrep(str(cache/f'{i}.brep'))
        return parts,info
    parts=[]
    for a in base:
        n=a['name']
        if n in ['Boxed_Z_support','Front_Z_frame','Center_front_strut','Center_rear_strut'] or 'front_frame' in n or 'center_strut' in n or n=='M4x16_rear_strut_foot':continue
        a=dict(a)
        if n=='M4_rear_strut_deck_insert':a['name']='M4_cage_rear_deck_insert'
        if n.startswith('Z_support_deck_screw_'):
            i=int(n.rsplit('_',1)[1]);x,y=p['support_mounts_mm'][i];dt=p['deck_top_mm']
            a['shape']=cyl(1.95,12,(x,y,dt-6)).fuse(cyl(3.5,4,(x,y,dt+6)))
        parts.append(a)
    lay=info['arm_layout']|dict(z_origin=info['arm_parameters']['z_origin']+info['arm_z_shift_mm'])
    def add(name,s,printed=False,color='#71879a'):
        assert s.isValid() and len(s.Solids())==1,name
        parts.append(dict(name=name,shape=s,group='rotor',printed=printed,reference=not printed,keepout=False,context=True,source_name=None,color=color,flip=False))
    add('Cylindrical_Z_support',cage(p,lay),True,'#577eae')
    dt=p['deck_top_mm'];rear_y=-p['strut_bolt_radius_mm']
    add('M4x12_cage_rear_foot',cyl(1.95,12,(0,rear_y,dt-6)).fuse(cyl(3.5,4,(0,rear_y,dt+6))))
    cache.mkdir(parents=True,exist_ok=True)
    for i,a in enumerate(parts):a['shape'].exportBrep(str(cache/f'{i}.brep'))
    (cache/'parts.json').write_text(json.dumps([{k:v for k,v in a.items() if k not in ['shape','freeShape']} for a in parts]));(cache/'complete').write_text('1')
    return parts,info

if __name__=='__main__':
    parts,info=build();parent.export(parts,info,ROOT/'output/rigid-base2')
