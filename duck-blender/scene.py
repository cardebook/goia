import bpy, math, sys, random, pathlib, time, json
from mathutils import Vector
from math import sin,cos,pi
out=pathlib.Path(sys.argv[sys.argv.index("--")+1]);out.mkdir(parents=True,exist_ok=True)
bpy.ops.object.select_all(action="SELECT");bpy.ops.object.delete(use_global=False)
random.seed(43)
def mat(name,c,rough=.52,metal=0):
 m=bpy.data.materials.new(name);m.diffuse_color=(*c,1);m.use_nodes=True
 p=m.node_tree.nodes.get("Principled BSDF");p.inputs["Base Color"].default_value=(*c,1);p.inputs["Roughness"].default_value=rough;p.inputs["Metallic"].default_value=metal
 return m
yellow=mat("golden down",(1,.61,.045)); cream=mat("soft belly",(1,.79,.27)); wingmat=mat("wing golden amber",(1,.48,.025)); tip=mat("tail feather gold",(1,.67,.085))
orange=mat("tangerine bill and feet",(1,.20,.025),.38);darkorange=mat("bill seam",(0.37,.065,.016)); black=mat("eyes glossy",(.018,.012,.008),.16); white=mat("eye white",(.98,.96,.89),.24)
grass=mat("meadow",(.25,.46,.115)); path=mat("warm path",(.60,.43,.24));water=mat("pond teal",(.055,.40,.48),.17,.12);rim=mat("bank",(.21,.32,.115)); leafm=[mat("leaf"+str(i),c) for i,c in enumerate([(.12,.31,.06),(.29,.50,.10),(.45,.60,.17)])];stone=mat("river pebbles",(.38,.43,.38));trunk=mat("wood",(.28,.14,.065));pink=mat("flower",(.95,.50,.45));petal=mat("daisy",(.99,.88,.67))
def uv(name,loc,scale,material,parent=None,rot=None,segments=32,rings=16):
 bpy.ops.mesh.primitive_uv_sphere_add(segments=segments,ring_count=rings,location=loc)
 o=bpy.context.object;o.name=name;o.scale=scale
 if parent:o.parent=parent;o.location=loc
 if rot:o.rotation_euler=rot
 o.data.materials.append(material)
 for p in o.data.polygons:p.use_smooth=True
 return o
def empty(name,loc=(0,0,0),parent=None):
 o=bpy.data.objects.new(name,None);bpy.context.collection.objects.link(o);o.parent=parent;o.location=loc;return o
def tube(name,a,b,r1,r2,material,parent=None):
 a,b=Vector(a),Vector(b);d=b-a
 bpy.ops.mesh.primitive_cone_add(vertices=18,radius1=r1,radius2=r2,depth=d.length,location=(a+b)/2)
 o=bpy.context.object;o.name=name
 if parent:o.parent=parent;o.location=(a+b)/2
 o.rotation_euler=d.to_track_quat("Z","Y").to_euler();o.data.materials.append(material)
 for p in o.data.polygons:p.use_smooth=True
 return o
def plane(name,z,material,size=200):
 bpy.ops.mesh.primitive_plane_add(size=size,location=(0,0,z));o=bpy.context.object;o.name=name;o.data.materials.append(material);return o
plane("meadow",-0.09,grass)
# Long softly rounded path and a pond behind it.
uv("walking path",(0,-.08,-.13),(14,1.23,.14),path,segments=64,rings=20)
uv("grassy pond bank",(1,3.5,-.09),(7.5,2.4,.15),rim,segments=64,rings=20)
uv("pond",(1,3.57,-.035),(7.18,2.15,.095),water,segments=64,rings=24)
# Surface ripples as fine pale elliptical rings.
ripple=mat("reflected sky",(.31,.66,.68),.3)
for i in range(13):
 x=random.uniform(-4.3,5.6);y=random.uniform(2.2,4.7)
 if ((x-1)/7.0)**2+((y-3.57)/2.0)**2>0.85:continue
 uv("thin water highlight",(x,y,.064),(random.uniform(.13,.5),.016,.005),ripple,segments=16,rings=8)
# Plants made from simple geometry; avoid the walking area.
for i in range(68):
 x=random.uniform(-7,8);y=random.choice([random.uniform(1.15,1.65),random.uniform(-2.2,-1.45),random.uniform(5.5,6.3)])
 for j in range(3):
  h=random.uniform(.11,.32)
  o=uv("grass blade",(x+random.uniform(-.11,.11),y+random.uniform(-.07,.07),h*.46),(.023,.026,h*.53),random.choice(leafm),rot=(random.uniform(-.5,.5),random.uniform(-.52,.52),0),segments=10,rings=6)
for i in range(20):
 x=random.uniform(-7,7);y=random.uniform(1.15,1.55)
 uv("rounded bank pebble",(x,y,.035),(random.uniform(.07,.17),random.uniform(.05,.13),.07),stone,segments=16,rings=8)
for i in range(12):
 x=random.uniform(-6,6);y=random.choice([-1.65,1.33]);h=random.uniform(.18,.31)
 tube("flower stem",(x,y,0),(x,y,h),.014,.012,leafm[0])
 for j in range(5):uv("flower petal",(x+.045*cos(j*2*pi/5),y+.045*sin(j*2*pi/5),h),(.045,.033,.018),petal if i%2 else pink,segments=10,rings=6)
 uv("flower center",(x,y,h+.012),(.034,.034,.024),orange,segments=12,rings=6)
for i in range(11):
 x=-13+i*2.7+random.uniform(-.5,.5);y=random.uniform(6.7,9.3);h=random.uniform(2.4,4.7)
 tube("tree trunk",(x,y,0),(x+.12,y,h*.71),.15,.075,trunk)
 for j in range(3):
  uv("tree foliage",(x+random.uniform(-.65,.65),y+random.uniform(-.4,.4),h*.7+j*.32),(random.uniform(.85,1.3),random.uniform(.7,1.1),random.uniform(.8,1.2)),leafm[i%3],segments=20,rings=10)
# Duck faces +X. Body parent has a natural bob and waddling roll; two independent legs have planted/swing phases.
root=empty("Duck trajectory");body=empty("Torso bounce",parent=root)
uv("round duck body",(0,0,.92),(.66,.42,.49),yellow,body)
uv("cream breast",(.31,0,.91),(.38,.36,.41),cream,body,rot=(0,-.12,0))
for i in range(3):
 uv("tail feather "+str(i),(-.56,(i-1)*.12,1.08+(.06 if i==1 else 0)),(.37,.105,.115),tip,body,rot=(0,.48+(i-1)*.10,0))
uv("short neck",(.39,0,1.25),(.30,.29,.43),yellow,body,rot=(0,.16,0))
head=empty("Head control",(.52,0,1.57),body)
uv("round head",(0,0,0),(.38,.33,.365),yellow,head)
uv("upper duck bill",(.35,0,-.105),(.30,.235,.093),orange,head,rot=(0,.08,0))
uv("bill smile seam",(.36,0,-.165),(.269,.217,.024),darkorange,head)
uv("lower bill",(.345,0,-.185),(.255,.205,.064),orange,head)
for side in [-1,1]:
 uv("nostril",(.38,side*.14,-.034),(.033,.019,.014),darkorange,head)
 uv("eye white",(.12,side*.287,.045),(.125,.054,.15),white,head)
 uv("pupil",(.151,side*.328,.038),(.079,.029,.10),black,head)
 uv("catchlight",(.176,side*.35,.078),(.023,.012,.025),white,head)
 uv("small cheek",(.14,side*.295,-.13),(.088,.025,.048),cream,head)
wings=[]
for side in [-1,1]:
 w=empty("Wing "+str(side),(-.13,side*.335,.96),body);wings.append(w)
 uv("folded wing",(-.06,side*.04,0),(.43,.11,.25),wingmat,w,rot=(0,-.16,0))
 for j in range(3):
  uv("wing feather "+str(j),(-.25+j*.09,side*.107,-.035-j*.032),(.21,.035,.075),tip,w,rot=(0,-.22,0))
# Each foot mesh has a broad webbed outline, bevelled edges, rounded toes, and visible shank.
feet=[];legs=[]
for side in [-1,1]:
 foot=empty("Foot control "+str(side),(0,side*.19,.07),root);feet.append(foot)
 outline=[(-.12,-.07),(-.04,-.10),(.13,-.145),(.26,-.12),(.23,-.047),(.30,0),(.23,.05),(.26,.12),(.13,.145),(-.04,.10),(-.12,.07)]
 verts=[(x,y,z) for z in (-.033,.036) for x,y in outline];n=len(outline)
 faces=[tuple(range(n-1,-1,-1)),tuple(range(n,2*n))]+[(i,(i+1)%n,(i+1)%n+n,i+n) for i in range(n)]
 me=bpy.data.meshes.new("webbed foot mesh");me.from_pydata(verts,[],faces);me.update()
 o=bpy.data.objects.new("Webbed foot",me);bpy.context.collection.objects.link(o);o.parent=foot;o.data.materials.append(orange)
 mod=o.modifiers.new("Rounded web","BEVEL");mod.width=.035;mod.segments=3
 o.modifiers.new("Soft normals","WEIGHTED_NORMAL")
 for j in [-1,0,1]:uv("rounded toe",(.18,j*.075,.018),(.12,.045,.045),orange,foot,rot=(0,0,j*.22))
 leg=uv("orange shank",(0,side*.19,.36),(.055,.055,.27),orange,root);legs.append(leg)
# Motion with exactly matched ground speed during stance: no skating.
fps=24;frames=72;speed=.73;period=.82;stance=.62;travel=speed*period*stance
def key(obj,prop,f):obj.keyframe_insert(data_path=prop,frame=f)
for f in range(1,frames+1):
 t=(f-1)/fps;p=t/period;root.location=(-1.08+speed*t,0,0);key(root,"location",f)
 bob=.028*(1-cos(4*pi*p));roll=.055*sin(2*pi*p)
 body.location=(0,.026*sin(2*pi*p),bob);body.rotation_euler=(roll,.018*sin(4*pi*p),0)
 key(body,"location",f);key(body,"rotation_euler",f)
 head.location=(.52+.04*sin(4*pi*p),0,1.57+.025*sin(4*pi*p+.5));head.rotation_euler=(-roll*.5,.045*sin(4*pi*p+.6),.022*sin(2*pi*p))
 key(head,"location",f);key(head,"rotation_euler",f)
 for i,side in enumerate([-1,1]):
  q=(p+i*.5)%1
  if q<stance:x=travel/2-speed*period*q;z=.07;pitch=0
  else:
   u=(q-stance)/(1-stance);x=-travel/2+travel*(u*u*(3-2*u));z=.07+.17*sin(pi*u);pitch=.19*sin(2*pi*u)
  foot=feet[i];foot.location=(x,side*.19,z);foot.rotation_euler=(0,pitch,0);key(foot,"location",f);key(foot,"rotation_euler",f)
  hip=Vector((.015,side*.19,.65+bob));ankle=Vector((x-.055,side*.19,z+.025));d=hip-ankle;leg=legs[i]
  leg.location=(hip+ankle)/2;leg.rotation_euler=d.to_track_quat("Z","Y").to_euler();leg.scale=(.059,.059,d.length*.55);key(leg,"location",f);key(leg,"rotation_euler",f);key(leg,"scale",f)
  wings[i].rotation_euler=(side*(.04+.045*sin(2*pi*p+i*pi)),.04*sin(2*pi*p+i*pi),0);key(wings[i],"rotation_euler",f)
# Low tracking camera with subtle perspective so bill and both feet are visible.
bpy.ops.object.camera_add(location=(2,-6.5,2.65));cam=bpy.context.object;cam.name="Tracking camera";cam.data.lens=47;cam.data.sensor_width=36
scene=bpy.context.scene;scene.camera=cam
for f in [1,frames]:
 t=(f-1)/fps;x=-1.08+speed*t
 cam.location=(x+1.35,-6.25,2.42);target=Vector((x+.10,0,1.03));cam.rotation_euler=(target-cam.location).to_track_quat("-Z","Y").to_euler()
 key(cam,"location",f);key(cam,"rotation_euler",f)
def area(name,loc,power,color,size,target):
 bpy.ops.object.light_add(type="AREA",location=loc);l=bpy.context.object;l.name=name;l.data.energy=power;l.data.color=color;l.data.shape="DISK";l.data.size=size;l.rotation_euler=(Vector(target)-l.location).to_track_quat("-Z","Y").to_euler()
area("warm sunlight",(-3,-4,7),1100,(1,.88,.70),5,(0,0,0));area("sky fill",(4,3,5),700,(.67,.82,1),5,(0,0,1))
world=bpy.data.worlds.new("soft blue sky");scene.world=world;world.use_nodes=True;world.node_tree.nodes.get("Background").inputs[0].default_value=(.51,.68,.85,1);world.node_tree.nodes.get("Background").inputs[1].default_value=.5
scene.render.engine="CYCLES";scene.cycles.device="CPU";scene.cycles.samples=8;scene.cycles.use_denoising=True;scene.cycles.max_bounces=4
scene.render.resolution_x=640;scene.render.resolution_y=360;scene.render.resolution_percentage=100;scene.render.fps=fps;scene.frame_start=1;scene.frame_end=frames
scene.render.image_settings.file_format="PNG";scene.render.filepath=str(out/"frame-");scene.render.threads_mode="FIXED";scene.render.threads=4
scene.view_settings.view_transform="AgX"
scene.frame_set(1);bpy.ops.wm.save_as_mainfile(filepath=str(out/"duck-walk.blend"))
start=time.monotonic()
scene.frame_set(36);scene.render.filepath=str(out/"poster.png");bpy.ops.render.render(write_still=True)
scene.render.filepath=str(out/"frame-");bpy.ops.render.render(animation=True)
(out/"render-time.json").write_text(json.dumps({"elapsed_seconds":round(time.monotonic()-start,2),"frames":frames,"fps":fps,"width":640,"height":360,"device":"CPU","method":"original procedural Blender scene with animated feet; not neural generation or autonomous DirectorForge"},indent=2))
