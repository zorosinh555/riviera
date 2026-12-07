from pathlib import Path
import json, math, os
import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[1]
LIB = Path(r"D:\blender texture imp\all")
ROOMS = ROOT / "public/models/rooms.json"

def aim(obj, point):
    obj.rotation_euler = (Vector(point)-obj.location).to_track_quat('-Z','Y').to_euler()

def camera(name, position, point):
    data=bpy.data.cameras.new(name)
    ob=bpy.data.objects.new(name,data)
    bpy.context.collection.objects.link(ob)
    ob.location=position
    aim(ob,point)
    data.lens=24
    data.clip_start=.035
    data.clip_end=1800
    return ob

def area(name, position, watts, size, color, target=None):
    light=bpy.data.lights.new(name,'AREA')
    light.energy=watts
    light.shape='DISK'
    light.size=size
    light.color=color
    obj=bpy.data.objects.new(name,light)
    bpy.context.collection.objects.link(obj)
    obj.location=position
    if target: aim(obj,target)

def setup(name):
    sc=bpy.context.scene
    sc.render.engine='CYCLES'
    sc.cycles.samples=48
    sc.cycles.use_denoising=True
    sc.cycles.max_bounces=8
    sc.cycles.diffuse_bounces=4
    sc.cycles.glossy_bounces=4
    sc.cycles.transparent_max_bounces=10
    sc.render.resolution_x,sc.render.resolution_y=3840,2160
    sc.render.resolution_percentage=100
    sc.view_settings.view_transform='AgX'
    sc.view_settings.exposure=0.18
    if name=='tower':
        sc.camera=camera('Front elevation',(0,-224,49),(0,0,49))
        sc.camera.data.lens=32
        return
    world=bpy.data.worlds.new('Courtyard daylight')
    sc.world=world
    world.use_nodes=True
    nodes=world.node_tree.nodes
    background=nodes['Background']
    env=nodes.new('ShaderNodeTexEnvironment')
    env.image=bpy.data.images.load(str(ROOT/'public/media/venice-sunset.hdr'))
    env.image.pack()
    world.node_tree.links.new(env.outputs[0],background.inputs[0])
    background.inputs[1].default_value=.92
    # The light comes from the HDRI. Camera rays see the park outside the residence.
    parkmap=nodes.new('ShaderNodeTexEnvironment')
    from PIL import Image,ImageOps
    import tempfile
    park=Image.open(ROOT/'public/media/park-horizon.jpg').convert('RGB')
    sky=Image.new('RGB',(2048,1024))
    ground=park.crop((0,int(park.height*.75),park.width,park.height))
    strip=park.resize((512,296),Image.Resampling.LANCZOS)
    for i in range(4):
        tile=ImageOps.mirror(strip) if i%2 else strip
        sky.paste(tile,(i*512,387))
        sky.paste(tile.crop((0,0,512,1)).resize((512,387)),(i*512,0))
        sky.paste(ground.resize((512,342)),(i*512,682))
    path=Path(tempfile.gettempdir())/'riviera-park-sky.jpg';sky.save(path,quality=94)
    parkmap.image=bpy.data.images.load(str(path));parkmap.image.pack()
    viewbg=nodes.new('ShaderNodeBackground');viewbg.inputs[1].default_value=1.22
    world.node_tree.links.new(parkmap.outputs[0],viewbg.inputs[0])
    lightpath=nodes.new('ShaderNodeLightPath');mix=nodes.new('ShaderNodeMixShader')
    world.node_tree.links.new(lightpath.outputs['Is Camera Ray'],mix.inputs[0])
    world.node_tree.links.new(background.outputs[0],mix.inputs[1])
    world.node_tree.links.new(viewbg.outputs[0],mix.inputs[2])
    world.node_tree.links.new(mix.outputs[0],nodes['World Output'].inputs[0])
    rooms=json.loads(ROOMS.read_text())['rooms']
    for key,r in rooms.items():
        x,z,X,Z=r['bounds']
        px,py,pz=r['position'];tx,ty,tz=r['target']
        view=camera(key,(px,-pz,py),(tx,-tz,ty))
        if key=='living': sc.camera=view
        if key=='terrace': continue
        width,depth=X-x,Z-z
        center=((x+X)/2,-(z+Z)/2,2.52)
        area(key+' ceiling bounce',center,min(88,width*depth*3.6),min(2.2,width*.55,depth*.55),(1,.87,.72))
        if key.startswith('bed') or key in ('foyer','living','sitting5a','dining','passage'):
            area(key+' wall wash',(x+.38,center[1],2.33),26,1.1,(1,.82,.64),(x,center[1],1.05))
    area('Daylight from terrace',(-4.7,6.4,2.2),440,4.6,(.88,.94,1),(-5,2.2,.45))
    area('Daylight from east',(13.9,-1.5,2),250,2.7,(.88,.95,1),(8,-2,.55))

def gpu():
    prefs=bpy.context.preferences.addons['cycles'].preferences
    for backend in ('OPTIX','CUDA'):
        try:
            prefs.compute_device_type=backend
            prefs.refresh_devices()
            cards=[d for d in prefs.devices if d.type==backend]
            if cards:
                for d in prefs.devices: d.use=d in cards
                bpy.context.scene.cycles.device='GPU'
                return
        except (TypeError,RuntimeError): pass

def panoramas():
    from PIL import Image
    import tempfile
    scene=bpy.context.scene
    gpu()
    scene.cycles.samples=48
    scene.cycles.denoiser="OPTIX" if scene.cycles.device=="GPU" else "OPENIMAGEDENOISE"
    scene.cycles.denoising_use_gpu=True
    scene.render.use_simplify=True
    scene.cycles.texture_limit_render="4096"
    scene.cycles.adaptive_threshold=.032
    scene.render.resolution_x,scene.render.resolution_y=4096,2048
    scene.render.image_settings.file_format='JPEG'
    scene.render.image_settings.quality=96
    scene.render.use_persistent_data=True
    out=ROOT/'public/media/cycles'
    out.mkdir(exist_ok=True)
    temp=Path(tempfile.gettempdir())/f'riviera-room-render-{os.getpid()}.jpg'
    for key,r in json.loads(ROOMS.read_text())['rooms'].items():
        scamera=bpy.data.objects[key]
        scene.camera=scamera
        scamera.data.type='PANO'
        scamera.data.panorama_type='EQUIRECTANGULAR'
        aim(scamera,scamera.location+Vector((0,1,0)))
        scene.render.filepath=str(temp)
        bpy.ops.render.render(write_still=True)
        with Image.open(temp) as im: im.save(out/(key+'.webp'),quality=93,method=4)
        print("Panorama ready",key,flush=True)
    from marble_probes import build_probes
    build_probes()

def tower_windows():
    """Recessed room views behind the balcony doors, using the owner's room imagery."""
    from PIL import Image, ImageOps
    import tempfile
    directory=ROOT/'public/assets/rooms'
    tiles=('02_','03_','06_','08_','11_','12_','14_','16_')
    sheet=Image.new('RGB',(2048,512))
    for i,prefix in enumerate(tiles):
        with Image.open(next(directory.glob(prefix+'*'))) as image:
            sheet.paste(ImageOps.fit(image.convert('RGB'),(512,256)),((i%4)*512,(i//4)*256))
    path=Path(tempfile.gettempdir())/'riviera-window-interiors.jpg'
    sheet.save(path,quality=91)
    mat=bpy.data.materials.new('Occupied apartments beyond glazing')
    mat.use_nodes=True
    nodes=mat.node_tree.nodes; shader=nodes['Principled BSDF']
    tex=nodes.new('ShaderNodeTexImage');tex.image=bpy.data.images.load(str(path));tex.image.pack()
    mat.node_tree.links.new(tex.outputs[0],shader.inputs['Base Color'])
    mat.node_tree.links.new(tex.outputs[0],shader.inputs['Emission Color'])
    shader.inputs['Emission Strength'].default_value=.52
    vertices=[];faces=[];coords=[]
    for floor in range(33):
        if floor==17: continue
        z=4.80+floor*3.05
        for sx in (-1,1):
            for sy in (-1,1):
                for n,(a,b) in enumerate([(6.63,15.31),(24.53,29.39)]):
                    left,right=sorted((sx*a,sx*b))
                    k=len(vertices)
                    vertices += [(left,sy*17.78,z+.405),(right,sy*17.78,z+.405),
                                 (right,sy*17.78,z+2.91),(left,sy*17.78,z+2.91)]
                    faces.append((k,k+1,k+2,k+3) if sy==-1 else (k+1,k,k+3,k+2))
                    tile=(floor*5+(sx+1)*2+n+sy)%8
                    u=(tile%4)/4;v=(tile//4)/2
                    coords.extend([(u+.001,v+.002),(u+.249,v+.002),(u+.249,v+.498),(u+.001,v+.498)])
    mesh=bpy.data.meshes.new('Window reveals');mesh.from_pydata(vertices,[],faces);mesh.update()
    uv=mesh.uv_layers.new()
    for i,coord in enumerate(coords): uv.data[i].uv=coord
    ob=bpy.data.objects.new('Recessed apartment interiors',mesh)
    bpy.context.collection.objects.link(ob);mesh.materials.append(mat)

def tower_park():
    """Native landscaping for the Cycles elevation camera."""
    import random
    rng=random.Random(37)
    collection=bpy.data.collections.new('Landscape for elevation render')
    bpy.context.scene.collection.children.link(collection)
    def textured(name,file,alpha=False):
        mat=bpy.data.materials.new(name); mat.use_nodes=True
        nt=mat.node_tree;bs=nt.nodes['Principled BSDF']
        tex=nt.nodes.new('ShaderNodeTexImage');tex.image=bpy.data.images.load(str(ROOT/'public/media'/file));tex.image.pack()
        nt.links.new(tex.outputs['Color'],bs.inputs['Base Color'])
        if alpha: nt.links.new(tex.outputs['Alpha'],bs.inputs['Alpha'])
        return mat
    leaves=textured('Distant island tree foliage','park-tree.png',True)
    horizon=textured('Distant city and canopy','park-horizon.jpg')
    mesh=bpy.data.meshes.new('Park elevation')
    mesh.from_pydata([(-.5,0,0),(.5,0,0),(.5,0,1),(-.5,0,1)],[],[(0,1,2,3)])
    uv=mesh.uv_layers.new()
    for i,coord in enumerate([(0,0),(1,0),(1,1),(0,1)]):uv.data[i].uv=coord
    mesh.materials.append(leaves)
    for i in range(2800):
        x=rng.uniform(-320,320);y=rng.uniform(-68,260)
        if abs(x)<54 and y<44 or -49<y<-35:continue
        obj=bpy.data.objects.new('Park tree',mesh);collection.objects.link(obj)
        h=rng.uniform(7.2,14.8)
        obj.location=(x,y,-.3);obj.scale=(h*rng.uniform(.85,1.2),1,h)
        obj.rotation_euler.z=rng.uniform(-.42,.42)
    # Extend the photographed skyline upward to keep the backdrop continuous above the crown.
    import tempfile
    from PIL import Image
    base=Image.open(ROOT/'public/media/park-horizon.jpg').convert('RGB')
    w,h=base.size
    extended=Image.new('RGB',(w,h*2))
    extended.paste(base,(0,h))
    top=base.crop((0,0,w,1)).resize((w,h))
    blue=Image.new('RGB',(w,h),(42,128,232))
    mask=Image.linear_gradient('L').resize((w,h))
    extended.paste(Image.composite(top,blue,mask),(0,0))
    skyfile=Path(tempfile.gettempdir())/'riviera-skyline.jpg'
    extended.save(skyfile,quality=94)
    nt=horizon.node_tree
    node=next(n for n in nt.nodes if n.type=='TEX_IMAGE')
    node.image=bpy.data.images.load(str(skyfile));node.image.pack()
    emission=nt.nodes.new('ShaderNodeEmission');emission.inputs[1].default_value=.92
    nt.links.new(node.outputs[0],emission.inputs[0]);nt.links.new(emission.outputs[0],nt.nodes['Material Output'].inputs[0])
    hm=mesh.copy();hm.materials.clear();hm.materials.append(horizon)
    for i in range(-2,3):
        ob=bpy.data.objects.new('Distant park skyline',hm);collection.objects.link(ob)
        ob.location=(i*235,285,-53);ob.scale=(235*(-1 if i%2 else 1),1,320)
    def pavement(name,coords,mat,scale):
        ground=bpy.data.meshes.new(name);ground.from_pydata(coords,[],[(0,1,2,3)])
        uv=ground.uv_layers.new()
        for i,(x,y,z) in enumerate(coords):uv.data[i].uv=(x/scale,y/scale)
        ground.materials.append(bpy.data.materials[mat])
        collection.objects.link(bpy.data.objects.new(name,ground))
    pavement('Park floor',[(-600,-260,-.26),(600,-260,-.26),(600,360,-.26),(-600,360,-.26)],'PH_Lawn_Grass',6)
    pavement('Boulevard',[(-380,-48,-.12),(380,-48,-.12),(380,-35,-.12),(-380,-35,-.12)],'PH_Driveway_Asphalt',4)
    return collection

def animate_tour():
    """Build a continuous, editable camera track through the apartment's circulation graph."""
    from bisect import bisect_right
    sc=bpy.context.scene
    rooms=json.loads(ROOMS.read_text())['rooms']
    sequence=['foyer','passage','living','terrace','sitting5a','kitchen','dining','bath7',
              'bed4a','bathtoa','bath7a','bed12','bed11','bath1a','bed10','utility10a',
              'bed9','bath9a','bed8','bath8a']
    def pos(v):return Vector((v[0],-v[2],v[1]))
    def towards(a,b): return (b-a).to_track_quat('-Z','Y')
    def route(a,b):
        left=a['path'];right=b['path'];n=0
        while n<min(len(left),len(right)) and left[n]==right[n]: n+=1
        knots=[pos(v) for v in left[max(n-1,0):][::-1]+right[n:]]
        pts=[knots[0]]
        for i in range(1,len(knots)-1):
            k=knots[i];r=min(.23,(k-knots[i-1]).length*.28,(k-knots[i+1]).length*.28)
            enter=k+(knots[i-1]-k).normalized()*r
            exit=k+(knots[i+1]-k).normalized()*r
            for j in range(9):
                t=j/8;pts.append(enter*(1-t)**2+k*(2*t*(1-t))+exit*t*t)
        pts.append(knots[-1])
        lengths=[0.]
        for a,b in zip(pts,pts[1:]):lengths.append(lengths[-1]+(b-a).length)
        def sample(d):
            i=max(0,min(len(pts)-2,bisect_right(lengths,d)-1))
            t=min(1,max(0,(d-lengths[i])/max(.00001,lengths[i+1]-lengths[i])))
            return pts[i].lerp(pts[i+1],t)
        return lengths[-1],sample
    first=rooms[sequence[0]]
    cam=camera('Residence guided walkthrough',pos(first['position']),pos(first['target']))
    cam.data.lens=22;cam.rotation_mode='QUATERNION'
    frame=1
    previous=cam.rotation_quaternion.copy()
    def key(f,p,q):
        nonlocal previous
        q.make_compatible(previous);previous=q.copy()
        cam.location=p;cam.rotation_quaternion=q
        cam.keyframe_insert(data_path='location',frame=f)
        cam.keyframe_insert(data_path='rotation_quaternion',frame=f)
    sc.render.fps=30
    for i,room in enumerate(sequence):
        a=rooms[room];p=pos(a['position']); view=towards(p,pos(a['target']))
        sc.timeline_markers.new(room,frame=frame)
        key(frame,p,view);frame+=38;key(frame,p,view)
        if i==len(sequence)-1:break
        b=rooms[sequence[i+1]];end=pos(b['position']);end_view=towards(end,pos(b['target']))
        length,sample=route(a,b)
        duration=max(50,round(length/1.7*30))
        for offset in range(3,duration,3):
            t=offset/duration
            d=length*t*t*(3-2*t)
            eye=sample(d)
            direction=towards(sample(max(0,d-.16)),sample(min(length,d+.44)))
            v=min(1,t/.2);v=v*v*(3-2*v)
            q=view.slerp(direction,v)
            v=max(0,min(1,(t-.73)/.27));v=v*v*(3-2*v)
            key(frame+offset,eye,q.slerp(end_view,v))
        frame+=duration
    sc.camera=cam;sc.frame_start=1;sc.frame_end=frame;sc.frame_set(1)

def boulevard_cars():
    from mathutils import Matrix
    source=Path(r'D:\repos\three.js\examples\models\gltf\ferrari.glb')
    before=set(bpy.context.scene.objects)
    bpy.ops.import_scene.gltf(filepath=str(source))
    added=set(bpy.context.scene.objects)-before
    pieces=[o for o in added if o.type=='MESH']
    bounds=[ob.matrix_world@Vector(v) for ob in pieces for v in ob.bound_box]
    bottom=min(v.z for v in bounds)
    for ob in pieces:
        if ob.name=='glass':
            ob.data.materials.clear();ob.data.materials.append(bpy.data.materials['PH_Glass_Night'])
        world=ob.matrix_world.copy();ob.parent=None;ob.matrix_world=world
        if len(ob.data.polygons) >= 200:
            mod = ob.modifiers.new('DecCar', 'DECIMATE')
            mod.ratio = 0.05
            deps = bpy.context.evaluated_depsgraph_get()
            new_me = bpy.data.meshes.new_from_object(ob.evaluated_get(deps), preserve_all_data_layers=True, depsgraph=deps)
            ob.modifiers.clear()
            old_me = ob.data
            ob.data = new_me
            if old_me.users == 0: bpy.data.meshes.remove(old_me)
    bpy.ops.object.select_all(action='DESELECT')
    for ob in pieces:ob.select_set(True)
    bpy.context.view_layer.objects.active=pieces[0]
    bpy.ops.object.join()
    auto=bpy.context.object
    auto.name='Boulevard sports coupe'
    auto['model_credit']='Ferrari 458 Italia — vicent091036, via three.js examples'
    auto['model_source']='https://sketchfab.com/models/57bf6cc56931426e87494f554df1dab6'
    world=auto.matrix_world.copy()
    auto.matrix_world=Matrix.Translation((-24,-43.5,-bottom+.035)) @ Matrix.Rotation(math.pi/2,4,'Z') @ world
    for slot in auto.material_slots:
        if slot.material and slot.material.name=='Body_Color':
            slot.link='OBJECT';slot.material=bpy.data.materials['PH_Car_White']
    other=auto.copy();bpy.context.collection.objects.link(other)
    other.matrix_world=Matrix.Translation((12,-45.2,-bottom+.035)) @ Matrix.Rotation(-math.pi/2,4,'Z') @ world
    for slot in other.material_slots:
        if slot.material and slot.material.name=='PH_Car_White':slot.material=bpy.data.materials['PH_Car_Silver']
    for ob in list(added):
        try:
            if ob.type=='EMPTY':bpy.data.objects.remove(ob,do_unlink=True)
        except ReferenceError:pass
