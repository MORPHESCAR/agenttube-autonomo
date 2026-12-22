"""Cenas 3D estilizadas para o canal, geradas por código no Blender (módulo bpy).

Uso (renderiza um quadro de teste):
    python blender/cenas.py --cena mar --quadro 1 --saida /tmp/mar.png --largura 640
Uso (renderiza a animação como sequência de PNGs):
    python blender/cenas.py --cena mar --saida /tmp/mar/ --animar

Cenas: mar (nascer do sol sobre o mar), estrelas (céu estrelado), luz (raios de luz com poeira dourada).
Todas rodam só em processador (Cycles), pensadas para o GitHub Actions. A animação é de movimento
lento, renderizada em poucos quadros por segundo; o ffmpeg completa os quadros e fecha o loop.
"""
import argparse, math, os, random, sys
import bpy

SEGUNDOS = 10
FPS_RENDER = 12          # quadros realmente renderizados por segundo (o ffmpeg interpola até 30)


def limpar(largura, altura, amostras):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'
    sc.cycles.device = 'CPU'
    sc.cycles.samples = amostras
    sc.cycles.use_denoising = True
    sc.cycles.max_bounces = 3
    sc.render.resolution_x, sc.render.resolution_y = largura, altura
    sc.render.resolution_percentage = 100
    sc.render.fps = FPS_RENDER
    sc.frame_start, sc.frame_end = 1, SEGUNDOS * FPS_RENDER
    ids = [v.identifier for v in sc.view_settings.bl_rna.properties['view_transform'].enum_items]
    sc.view_settings.view_transform = 'AgX' if 'AgX' in ids else ('Filmic' if 'Filmic' in ids else 'Standard')
    return sc


def mundo(sc):
    w = bpy.data.worlds.new('mundo'); sc.world = w; w.use_nodes = True
    nt = w.node_tree; nt.nodes.clear()
    return nt


def camera(loc, rot, lente=35):
    bpy.ops.object.camera_add(location=loc, rotation=tuple(math.radians(r) for r in rot))
    c = bpy.context.object; c.data.lens = lente
    bpy.context.scene.camera = c
    return c


def material_emissivo(nome, cor, forca):
    m = bpy.data.materials.new(nome); m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear()
    em = nt.nodes.new('ShaderNodeEmission'); em.inputs['Color'].default_value = cor; em.inputs['Strength'].default_value = forca
    sai = nt.nodes.new('ShaderNodeOutputMaterial'); nt.links.new(em.outputs[0], sai.inputs[0])
    return m


# ---------------------------------------------------------------- mar ao amanhecer
def cena_mar(sc):
    nt = mundo(sc)
    sky = nt.nodes.new('ShaderNodeTexSky')
    sky.sky_type = 'SINGLE_SCATTERING'
    sky.sun_elevation = math.radians(2.0); sky.sun_rotation = math.radians(0)
    sky.sun_disc = True; sky.sun_size = math.radians(1.2); sky.sun_intensity = 0.45; sky.air_density = 1.3; sky.aerosol_density = 1.5
    bg = nt.nodes.new('ShaderNodeBackground'); bg.inputs['Strength'].default_value = 1.0
    sai = nt.nodes.new('ShaderNodeOutputWorld')
    nt.links.new(sky.outputs[0], bg.inputs[0]); nt.links.new(bg.outputs[0], sai.inputs[0])

    bpy.ops.mesh.primitive_plane_add(size=600); mar = bpy.context.object
    m = bpy.data.materials.new('mar'); m.use_nodes = True
    t = m.node_tree; b = t.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (0.02, 0.07, 0.10, 1)
    b.inputs['Roughness'].default_value = 0.06
    tc = t.nodes.new('ShaderNodeTexCoord'); mp = t.nodes.new('ShaderNodeMapping')
    ru = t.nodes.new('ShaderNodeTexNoise'); ru.inputs['Scale'].default_value = 0.9; ru.inputs['Detail'].default_value = 6
    ru.noise_dimensions = '4D'
    bump = t.nodes.new('ShaderNodeBump'); bump.inputs['Strength'].default_value = 0.35; bump.inputs['Distance'].default_value = 0.6
    mp.inputs['Scale'].default_value = (0.35, 1.6, 1.0)
    t.links.new(tc.outputs['Object'], mp.inputs[0]); t.links.new(mp.outputs[0], ru.inputs['Vector'])
    t.links.new(ru.outputs['Fac'], bump.inputs['Height']); t.links.new(bump.outputs[0], b.inputs['Normal'])
    ru.inputs['W'].default_value = 0
    ru.inputs['W'].keyframe_insert('default_value', frame=sc.frame_start)
    ru.inputs['W'].default_value = 3.0
    ru.inputs['W'].keyframe_insert('default_value', frame=sc.frame_end)
    mar.data.materials.append(m)
    sc.view_settings.exposure = -3.2
    camera((0, 0, 1.6), (91.5, 0, 0), 32)


# ---------------------------------------------------------------- céu estrelado
def cena_estrelas(sc):
    nt = mundo(sc)
    tc = nt.nodes.new('ShaderNodeTexCoord'); mp = nt.nodes.new('ShaderNodeMapping')
    vor = nt.nodes.new('ShaderNodeTexVoronoi'); vor.feature = 'F1'
    vor.inputs['Scale'].default_value = 200
    estr = nt.nodes.new('ShaderNodeMath'); estr.operation = 'LESS_THAN'; estr.inputs[1].default_value = 0.022
    bril = nt.nodes.new('ShaderNodeMath'); bril.operation = 'MULTIPLY'; bril.inputs[1].default_value = 12
    # estrelas grandes e raras
    vor2 = nt.nodes.new('ShaderNodeTexVoronoi'); vor2.feature = 'F1'; vor2.inputs['Scale'].default_value = 60
    e2 = nt.nodes.new('ShaderNodeMath'); e2.operation = 'LESS_THAN'; e2.inputs[1].default_value = 0.035
    b2 = nt.nodes.new('ShaderNodeMath'); b2.operation = 'MULTIPLY'; b2.inputs[1].default_value = 30
    soma = nt.nodes.new('ShaderNodeMath'); soma.operation = 'ADD'
    # faixa luminosa suave, estilo Via Láctea
    nz = nt.nodes.new('ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = 2.2; nz.inputs['Detail'].default_value = 8
    sep = nt.nodes.new('ShaderNodeSeparateXYZ'); faixa = nt.nodes.new('ShaderNodeMath'); faixa.operation = 'SUBTRACT'
    absz = nt.nodes.new('ShaderNodeMath'); absz.operation = 'ABSOLUTE'
    inv = nt.nodes.new('ShaderNodeMath'); inv.operation = 'SUBTRACT'; inv.inputs[0].default_value = 0.55
    ramp_f = nt.nodes.new('ShaderNodeValToRGB'); ramp_f.color_ramp.elements[0].position = 0.0
    ramp_f.color_ramp.elements[0].color = (0, 0, 0, 1); ramp_f.color_ramp.elements[1].position = 0.55
    ramp_f.color_ramp.elements[1].color = (0.35, 0.42, 0.7, 1)
    mult = nt.nodes.new('ShaderNodeMixRGB'); mult.blend_type = 'MULTIPLY'; mult.inputs[0].default_value = 1.0
    cor_estrela = nt.nodes.new('ShaderNodeMixRGB'); cor_estrela.blend_type = 'MIX'
    base = nt.nodes.new('ShaderNodeMixRGB'); base.blend_type = 'ADD'; base.inputs[0].default_value = 1.0
    bg = nt.nodes.new('ShaderNodeBackground'); sai = nt.nodes.new('ShaderNodeOutputWorld')
    # céu de fundo azul-noite com gradiente vertical
    sep2 = nt.nodes.new('ShaderNodeSeparateXYZ'); grad = nt.nodes.new('ShaderNodeValToRGB')
    grad.color_ramp.elements[0].position = 0.0; grad.color_ramp.elements[0].color = (0.004, 0.006, 0.02, 1)
    grad.color_ramp.elements[1].position = 1.0; grad.color_ramp.elements[1].color = (0.003, 0.012, 0.045, 1)
    L = nt.links.new
    L(tc.outputs['Generated'], mp.inputs[0])
    mp.inputs['Rotation'].default_value = (0, 0, 0)
    mp.inputs['Rotation'].keyframe_insert('default_value', frame=sc.frame_start)
    mp.inputs['Rotation'].default_value = (0, 0, math.radians(8))
    mp.inputs['Rotation'].keyframe_insert('default_value', frame=sc.frame_end)
    tc.outputs['Window']  # só para manter a referência
    L(mp.outputs[0], vor.inputs['Vector']); L(vor.outputs['Distance'], estr.inputs[0]); L(estr.outputs[0], bril.inputs[0])
    L(mp.outputs[0], vor2.inputs['Vector']); L(vor2.outputs['Distance'], e2.inputs[0]); L(e2.outputs[0], b2.inputs[0])
    L(bril.outputs[0], soma.inputs[0]); L(b2.outputs[0], soma.inputs[1])
    L(mp.outputs[0], nz.inputs['Vector']); L(mp.outputs[0], sep.inputs[0])
    L(sep.outputs['Y'], absz.inputs[0]); L(absz.outputs[0], inv.inputs[1]); L(inv.outputs[0], ramp_f.inputs[0])
    L(ramp_f.outputs[0], mult.inputs[1]); L(nz.outputs['Fac'], mult.inputs[2])
    cor_estrela.inputs['Color1'].default_value = (0.8, 0.88, 1.0, 1); cor_estrela.inputs['Color2'].default_value = (1.0, 0.92, 0.75, 1)
    L(nz.outputs['Fac'], cor_estrela.inputs['Fac'])
    est_cor = nt.nodes.new('ShaderNodeMixRGB'); est_cor.blend_type = 'MULTIPLY'; est_cor.inputs[0].default_value = 1.0
    L(soma.outputs[0], est_cor.inputs[1]); L(cor_estrela.outputs[0], est_cor.inputs[2])
    L(tc.outputs['Generated'], sep2.inputs[0]); L(sep2.outputs['Z'], grad.inputs[0])
    b1 = nt.nodes.new('ShaderNodeMixRGB'); b1.blend_type = 'ADD'; b1.inputs[0].default_value = 1.0
    L(grad.outputs[0], b1.inputs[1]); L(mult.outputs[0], b1.inputs[2])
    base.inputs[0].default_value = 1.0
    L(b1.outputs[0], base.inputs[1]); L(est_cor.outputs[0], base.inputs[2])
    L(base.outputs[0], bg.inputs[0]); L(bg.outputs[0], sai.inputs[0])
    # colinas escuras em silhueta
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=220, y_subdivisions=220, size=300, location=(0, 40, -2)); col = bpy.context.object
    tex = bpy.data.textures.new('rel', 'CLOUDS'); tex.noise_scale = 22
    d = col.modifiers.new('desl', 'DISPLACE'); d.texture = tex; d.strength = 12; d.mid_level = 0.35
    mm = bpy.data.materials.new('sil'); mm.use_nodes = True
    mm.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = (0.002, 0.003, 0.006, 1)
    mm.node_tree.nodes['Principled BSDF'].inputs['Roughness'].default_value = 1
    col.data.materials.append(mm)
    sc.cycles.use_denoising = False
    sc.cycles.samples = max(sc.cycles.samples, 48)
    sc.view_settings.exposure = 0.6
    camera((0, -30, 2.0), (99, 0, 0), 28)


# ---------------------------------------------------------------- raios de luz e poeira dourada
def cena_luz(sc):
    nt = mundo(sc)
    sep = nt.nodes.new('ShaderNodeSeparateXYZ'); tc = nt.nodes.new('ShaderNodeTexCoord')
    ramp = nt.nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].position = 0.2; ramp.color_ramp.elements[0].color = (0.02, 0.012, 0.012, 1)
    ramp.color_ramp.elements[1].position = 0.9; ramp.color_ramp.elements[1].color = (0.16, 0.09, 0.04, 1)
    bg = nt.nodes.new('ShaderNodeBackground'); sai = nt.nodes.new('ShaderNodeOutputWorld')
    nt.links.new(tc.outputs['Generated'], sep.inputs[0]); nt.links.new(sep.outputs['Z'], ramp.inputs[0])
    nt.links.new(ramp.outputs[0], bg.inputs[0]); nt.links.new(bg.outputs[0], sai.inputs[0])
    random.seed(7)
    # feixes: planos longos, translúcidos, com borda suave, inclinados
    mf = bpy.data.materials.new('feixe'); mf.use_nodes = True
    t = mf.node_tree; t.nodes.clear()
    tcx = t.nodes.new('ShaderNodeTexCoord'); sp = t.nodes.new('ShaderNodeSeparateXYZ')
    g = t.nodes.new('ShaderNodeMath'); g.operation = 'SUBTRACT'; g.inputs[0].default_value = 0.5
    a = t.nodes.new('ShaderNodeMath'); a.operation = 'ABSOLUTE'
    m2 = t.nodes.new('ShaderNodeMath'); m2.operation = 'MULTIPLY'; m2.inputs[1].default_value = 2.0
    inv = t.nodes.new('ShaderNodeMath'); inv.operation = 'SUBTRACT'; inv.inputs[0].default_value = 1.0
    pw = t.nodes.new('ShaderNodeMath'); pw.operation = 'POWER'; pw.inputs[1].default_value = 2.2
    fy = t.nodes.new('ShaderNodeMath'); fy.operation = 'MULTIPLY'
    gy = t.nodes.new('ShaderNodeMath'); gy.operation = 'POWER'; gy.inputs[1].default_value = 1.4
    em = t.nodes.new('ShaderNodeEmission'); em.inputs['Color'].default_value = (1.0, 0.78, 0.42, 1); em.inputs['Strength'].default_value = 1.6
    tr = t.nodes.new('ShaderNodeBsdfTransparent'); mix = t.nodes.new('ShaderNodeMixShader')
    forca = t.nodes.new('ShaderNodeMath'); forca.operation = 'MULTIPLY'; forca.inputs[1].default_value = 0.55
    so = t.nodes.new('ShaderNodeOutputMaterial')
    L = t.links.new
    L(tcx.outputs['UV'], sp.inputs[0]); L(sp.outputs['X'], g.inputs[1]); L(g.outputs[0], a.inputs[0])
    L(a.outputs[0], m2.inputs[0]); L(m2.outputs[0], inv.inputs[1]); L(inv.outputs[0], pw.inputs[0])
    L(sp.outputs['Y'], gy.inputs[0]); L(pw.outputs[0], fy.inputs[0]); L(gy.outputs[0], fy.inputs[1])
    L(fy.outputs[0], forca.inputs[0]); L(forca.outputs[0], mix.inputs['Fac'])
    L(tr.outputs[0], mix.inputs[1]); L(em.outputs[0], mix.inputs[2]); L(mix.outputs[0], so.inputs[0])
    for i, (x, larg, giro, fase) in enumerate([(-5.5, 3.2, 22, 0.0), (-1.5, 2.2, 19, 1.7), (2.5, 3.6, 25, 3.1), (6.0, 2.4, 21, 4.4)]):
        bpy.ops.mesh.primitive_plane_add(size=1, location=(x, 6, 4.5))
        p = bpy.context.object; p.scale = (larg, 22, 1); p.rotation_euler = (math.radians(90), math.radians(giro), 0)
        p.data.materials.append(mf)
        # o feixe respira devagar: desloca de leve ao longo do loop
        p.location.x = x
        p.keyframe_insert('location', frame=sc.frame_start)
        p.location.x = x + 0.8 * (1 if i % 2 else -1)
        p.keyframe_insert('location', frame=sc.frame_end)
    # poeira: pequenas esferas emissivas subindo devagar
    md = material_emissivo('poeira', (1.0, 0.7, 0.32, 1), 1.5)
    for i in range(170):
        x = random.uniform(-9, 9); z = random.uniform(-1, 9); y = random.uniform(-2, 8)
        r = random.uniform(0.008, 0.026)
        bpy.ops.mesh.primitive_uv_sphere_add(radius=r, segments=8, ring_count=6, location=(x, y, z))
        s = bpy.context.object; s.data.materials.append(md)
        for poly in s.data.polygons: poly.use_smooth = True
        dx = random.uniform(-0.5, 0.5); dz = random.uniform(0.6, 1.4)
        s.keyframe_insert('location', frame=sc.frame_start)
        s.location = (x + dx, y, z + dz)
        s.keyframe_insert('location', frame=sc.frame_end)
    c = camera((0, -9, 3.2), (86, 0, 0), 40)
    c.data.dof.use_dof = True; c.data.dof.focus_distance = 9.0; c.data.dof.aperture_fstop = 1.6


CENAS = {'mar': cena_mar, 'estrelas': cena_estrelas, 'luz': cena_luz}


def main():
    ap = argparse.ArgumentParser(description='Renderiza uma cena 3D do canal')
    ap.add_argument('--cena', required=True, choices=sorted(CENAS))
    ap.add_argument('--saida', required=True)
    ap.add_argument('--quadro', type=int, default=0, help='renderiza só este quadro de teste')
    ap.add_argument('--animar', action='store_true')
    ap.add_argument('--largura', type=int, default=1280)
    ap.add_argument('--altura', type=int, default=0, help='0 = proporção 16:9')
    ap.add_argument('--vertical', action='store_true', help='formato 9:16 para Shorts')
    ap.add_argument('--amostras', type=int, default=32)
    a = ap.parse_args(sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else None)
    larg = a.largura
    alt = a.altura or round(larg * 9 / 16)
    if a.vertical:
        larg, alt = alt, larg
    sc = limpar(larg, alt, a.amostras)
    CENAS[a.cena](sc)
    if a.animar:
        os.makedirs(a.saida, exist_ok=True)
        sc.render.image_settings.file_format = 'PNG'
        sc.render.filepath = os.path.join(a.saida, 'q_')
        bpy.ops.render.render(animation=True)
    else:
        sc.frame_set(a.quadro or sc.frame_start)
        sc.render.image_settings.file_format = 'PNG'
        sc.render.filepath = a.saida
        bpy.ops.render.render(write_still=True)


if __name__ == '__main__':
    main()
