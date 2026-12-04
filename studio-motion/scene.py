"""Original procedural motion design for Au Bon Livre. Blender 4.5 Cycles CPU."""
import bpy, math, sys
from pathlib import Path
from mathutils import Vector
from math import sin,cos,pi
out=Path(sys.argv[sys.argv.index("--")+1]).resolve();out.mkdir(parents=True,exist_ok=True)
bpy.ops.object.select_all(action="SELECT");bpy.ops.object.delete(use_global=False)
scene=bpy.context.scene
scene.render.engine="CYCLES";scene.cycles.device="CPU";scene.cycles.samples=12
scene.cycles.use_denoising=True
scene.render.threads_mode="FIXED";scene.render.threads=4
scene.render.resolution_x=576;scene.render.resolution_y=480;scene.render.resolution_percentage=100
scene.render.fps=24;scene.frame_start=1;scene.frame_end=96
scene.render.image_settings.file_format="PNG";scene.render.image_settings.color_mode="RGB"
scene.view_settings.view_transform="AgX"
scene.world.color=(.20,.16,.28)
def mat(name,color,metal=0,rough=.45,glow=0):
 m=bpy.data.materials.new(name);m.diffuse_color=(*color,1);m.use_nodes=True
 p=m.node_tree.nodes.get("Principled BSDF");p.inputs["Base Color"].default_value=(*color,1);p.inputs["Metallic"].default_value=metal;p.inputs["Roughness"].default_value=rough
 if glow:p.inputs["Emission Color"].default_value=(*color,1);p.inputs["Emission Strength"].default_value=glow
 return m
violet=mat("Velvet lilac",(.22,.085,.58),.25,.25)
deep=mat("Ink violet",(.065,.027,.19),.25,.32)
paper=mat("Ivory paper",(.95,.83,.63),0,.68)
paper2=mat("Warm page edges",(.67,.46,.27),.03,.62)
gold=mat("Champagne foil",(.95,.59,.19),.7,.25)
rose=mat("Peach ceramic",(.90,.32,.25),.12,.34)
mint=mat("Mint",(.17,.62,.56),.15,.30)
glow=mat("Golden sound",(.99,.48,.12),.3,.28,.7)
lav=mat("Lavender sound",(.53,.37,.98),.3,.25,.6)
floor=mat("Powder lilac",(.36,.26,.56),0,.74)
ink=mat("Printed strokes",(.30,.19,.28),0,.8)
def assign(o,m,parent=None):
 o.data.materials.append(m)
 if parent:o.parent=parent
 return o
def cube(name,loc,dimensions,m,bevel=.05,parent=None):
 bpy.ops.mesh.primitive_cube_add(size=1,location=loc);o=bpy.context.object;o.name=name;o.dimensions=dimensions
 bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
 if bevel:
  mod=o.modifiers.new("Soft rounded edges","BEVEL");mod.width=bevel;mod.segments=4
  o.modifiers.new("Weighted normals","WEIGHTED_NORMAL")
 return assign(o,m,parent)
def sphere(name,loc,scale,m,parent=None):
 bpy.ops.mesh.primitive_uv_sphere_add(segments=24,ring_count=12,location=loc);o=bpy.context.object;o.name=name;o.scale=scale
 for p in o.data.polygons:p.use_smooth=True
 return assign(o,m,parent)
def curve(name,pts,thick,m,parent=None,closed=False):
 c=bpy.data.curves.new(name,"CURVE");c.dimensions="3D";c.resolution_u=16;c.bevel_depth=thick;c.bevel_resolution=4
 s=c.splines.new("POLY");s.points.add(len(pts)-1)
 for p,co in zip(s.points,pts):p.co=(*co,1)
 s.use_cyclic_u=closed;o=bpy.data.objects.new(name,c);scene.collection.objects.link(o);return assign(o,m,parent)
def empty(name):
 o=bpy.data.objects.new(name,None);scene.collection.objects.link(o);return o
root=empty("Floating storybook");root.location=(0,0,.92)
# Covers, curved central spine, page blocks. Book lies open and is viewed at three-quarter angle.
for side in (-1,1):
 cover=cube("Leather cover "+str(side),(side*.84,0,-.16),(1.72,2.25,.13),violet,.065,root)
 cube("Gilded edge "+str(side),(side*.84,0,-.085),(1.65,2.13,.05),gold,.035,root)
 block=cube("Page block "+str(side),(side*.825,0,.015),(1.59,2.02,.16),paper,.045,root)
 for j in range(7):
  z=-.04+j*.018
  curve("Paper edge",[(side*.13,-1.02,z),(side*1.52,-1.02,z),(side*1.60,-.94,z)],.005,paper2,root)
cube("Leather spine",(0,0,-.12),(.25,2.27,.20),deep,.095,root)
def sheet(name,side,lift,material,parent):
 verts=[];faces=[];nx=28;ny=10
 for i in range(nx+1):
  u=i/nx;x=side*(.04+1.55*u)
  for j in range(ny+1):
   v=j/ny;y=(v-.5)*1.99
   z=.105+lift*sin(pi*u*.85)+.018*cos(pi*v)*u
   verts.append((x,y,z))
 for i in range(nx):
  for j in range(ny):
   a=i*(ny+1)+j;faces.append((a,a+ny+1,a+ny+2,a+1))
 mesh=bpy.data.meshes.new(name);mesh.from_pydata(verts,[],faces);mesh.update()
 o=bpy.data.objects.new(name,mesh);scene.collection.objects.link(o);assign(o,material,parent)
 for f in mesh.polygons:f.use_smooth=True
 mod=o.modifiers.new("Page thickness","SOLIDIFY");mod.thickness=.008
 return o
for side in (-1,1):
 sheet("Curved open page",side,.16,paper,root)
 # Deliberately abstract letterpress lines, not fake unreadable cover text.
 for j in range(10):
  y=.69-j*.139;length=.97-(.18 if j in (3,9) else 0)
  pts=[]
  for k in range(18):
   u=.20+length*k/17/1.55;x=side*(.04+1.55*u);z=.118+.16*sin(pi*u*.85)+.018*cos(pi*(y/1.99+.5))*u
   pts.append((x,y,z))
  curve("Letterpress rule",pts,.006,ink,root)
 # foil bookmark detail, kept on the cover
 curve("Fine foil",[(side*.17,-1.10,-.06),(side*1.48,-1.10,-.06)],.012,gold,root)
# Turning sheet with a distinct pivot at the spine and a gentle seamless flex cycle.
leaf=empty("Turning page hinge");leaf.parent=root
turn=sheet("Airborne page",1,.27,paper,leaf)
for j in range(6):
 y=.57-j*.17
 pts=[]
 for k in range(18):
  u=.2+.63*k/17;pts.append((.04+1.55*u,y,.118+.27*sin(pi*u*.85)+.018*cos(pi*(y/1.99+.5))*u))
 curve("Turning page letterpress",pts,.005,ink,leaf)
# Elegant arcs and stylized equalizer floating behind the book.
rings=empty("Sound ribbons")
for i in range(3):
 pts=[]
 for j in range(121):
  t=2*pi*j/120;rad=2.03+i*.24
  pts.append((rad*cos(t),.28+(.86+i*.1)*sin(t),1.37+.20*sin(t+1.2*i)))
 curve("Sound orbit "+str(i),pts,.022 if i!=1 else .014,gold if i==0 else lav,rings,True)
bars=empty("Floating equalizer");bars.location=(0,1.52,1.65)
bar_objects=[]
for i in range(17):
 x=(i-8)*.21;h=.12+.7*math.exp(-((i-8)/5)**2)*(.35+.65*abs(sin(i*1.5)))
 o=cube("Equalizer "+str(i),(x,0,h*.5),(.12,.12,h),lav if i%4 else gold,.055,bars);bar_objects.append((o,h))
dots=[]
for i in range(12):
 t=2*pi*i/12;r=2.22+.22*sin(i*2.7);loc=(r*cos(t),.75*sin(t),1.55+.45*sin(i*1.7))
 o=sphere("Sound particle",loc,(.041,.041,.041),gold if i%3==0 else mint,rings);dots.append((o,loc))
# clean studio platform and soft cinematic shadows
bpy.ops.mesh.primitive_cylinder_add(vertices=96,radius=2.4,depth=.16,location=(0,0,-.08));platform=bpy.context.object;assign(platform,deep)
bevel=platform.modifiers.new("Rounded plinth","BEVEL");bevel.width=.08;bevel.segments=5
platform.modifiers.new("Weighted normal","WEIGHTED_NORMAL")
bpy.ops.mesh.primitive_plane_add(size=200,location=(0,0,-.17));assign(bpy.context.object,floor)
def aim(o,target):o.rotation_euler=(Vector(target)-o.location).to_track_quat("-Z","Y").to_euler()
def area(name,loc,power,color,size):
 bpy.ops.object.light_add(type="AREA",location=loc);o=bpy.context.object;o.name=name;o.data.energy=power;o.data.color=color;o.data.shape="DISK";o.data.size=size;aim(o,(0,0,1))
area("Large softbox",(-4,-5,7),1100,(1,.80,.62),5)
area("Cool fill",(5,-1,4),850,(.65,.71,1),4)
area("Golden rim",(1,4,6),1400,(1,.63,.36),3.5)
bpy.ops.object.camera_add(location=(4.5,-7.3,5.6));cam=bpy.context.object;aim(cam,(0,.15,1.15));cam.data.type="ORTHO";cam.data.ortho_scale=6.4;scene.camera=cam
# Keyframe each sampled point of the periodic motion; frame 97 equals frame 1.
for f in range(1,98,4):
 t=2*pi*(f-1)/96
 root.location.z=.95+.10*sin(t);root.rotation_euler=(.035*sin(t+.5),-.10+.045*cos(t),.08*sin(t))
 root.keyframe_insert("location",frame=f);root.keyframe_insert("rotation_euler",frame=f)
 leaf.rotation_euler.y=-.44-.32*(.5+.5*sin(t-.7));leaf.keyframe_insert("rotation_euler",frame=f)
 rings.rotation_euler.z=.12*sin(t);rings.keyframe_insert("rotation_euler",frame=f)
 for i,(o,h) in enumerate(bar_objects):
  factor=.72+.28*sin(2*t+i*.72);o.scale.z=factor;o.location.z=h*factor*.5
  o.keyframe_insert("scale",frame=f);o.keyframe_insert("location",frame=f)
 for i,(o,loc) in enumerate(dots):
  o.location=(loc[0],loc[1],loc[2]+.12*sin(t+i));o.keyframe_insert("location",frame=f)
scene.frame_set(1);bpy.ops.wm.save_as_mainfile(filepath=str(out/"studio-motion.blend"))
scene.render.filepath=str(out/"poster.png");bpy.ops.render.render(write_still=True)
scene.render.filepath=str(out/"frame-");bpy.ops.render.render(animation=True)
