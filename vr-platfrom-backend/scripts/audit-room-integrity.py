"""Read GLB structure/materials without modifying any project assets."""
import json
import re
import struct
from pathlib import Path

def image_size(raw):
    if raw.startswith(b'\x89PNG'):
        return struct.unpack_from('>II', raw, 16)
    if raw.startswith(b'\xff\xd8'):
        offset = 2
        while offset + 4 < len(raw):
            if raw[offset] != 255:
                offset += 1
                continue
            marker = raw[offset + 1]
            offset += 2
            if marker in (0xD8, 0xD9):
                continue
            size = struct.unpack_from('>H', raw, offset)[0]
            if marker in (0xC0, 0xC1, 0xC2):
                height, width = struct.unpack_from('>HH', raw, offset + 3)
                return width, height
            offset += size
    raise ValueError('Unsupported image encoding')

root = Path(__file__).resolve().parents[1]
rows = []
details = []
for path in sorted((root / 'planner/public/assets/models').glob('*.glb')):
    raw = path.read_bytes()
    length = struct.unpack_from('<I', raw, 12)[0]
    data = json.loads(raw[20:20 + length])
    binary = raw[28 + length:]
    nodes = data['nodes']
    meshes = [n for n in nodes if 'mesh' in n]
    names = [n.get('name', '') for n in meshes]
    count = lambda pattern: sum(bool(re.search(pattern, n, re.I)) for n in names)
    floors = count(r'^(?!lamp)(?!.*stair).*floor')
    walls = count(r'^(?!lamp)(?!.*(?:stair|ceil)).*wall')
    ceilings = count(r'^(?!lamp)(?!.*fan).*(?:ceil|roof)')
    frames = count(r'^Wall_Doorframe')
    leaves = count(r'^Wall_Door_mesh')
    windows = count(r'^Wall_Window(?!glass)')
    glasses = [n for n in meshes if 'windowglass' in n.get('name', '').lower()]
    opaque_glass = []
    for node in glasses:
        mats = [data['materials'][p['material']] for p in data['meshes'][node['mesh']]['primitives'] if 'material' in p]
        if mats and all(m.get('alphaMode', 'OPAQUE') == 'OPAQUE' and not m.get('extensions', {}).get('KHR_materials_transmission') for m in mats):
            opaque_glass.append(node['name'])
    bad_uv = []
    for node in meshes:
        for primitive in data['meshes'][node['mesh']]['primitives']:
            mat = data.get('materials', [])[primitive['material']] if 'material' in primitive else {}
            texture = mat.get('pbrMetallicRoughness', {}).get('baseColorTexture')
            if texture is not None and f'TEXCOORD_{texture.get("texCoord", 0)}' not in primitive['attributes']:
                bad_uv.append(node.get('name', ''))
    lod_groups = []
    for parent in nodes:
        children = [nodes[i].get('name', '') for i in parent.get('children', [])]
        lod = [re.match(r'(.+)_LOD0*(\d+)$', n, re.I) for n in children]
        lod = [m for m in lod if m]
        families = {m[1].lower() for m in lod}
        if len(families) > 1:
            lod_groups.append(parent.get('name', '') + ': ' + ', '.join(sorted(families)))
    sizes = []
    for image in data.get('images', []):
        if 'bufferView' not in image:
            continue
        view = data['bufferViews'][image['bufferView']]
        start = view.get('byteOffset', 0)
        try:
            sizes.append(image_size(binary[start:start + view['byteLength']]))
        except Exception:
            pass
    low = sum(max(size) <= 512 for size in sizes)
    issues = []
    if not floors or not walls:
        issues.append('缺少原生房壳')
    if opaque_glass:
        issues.append(f'{len(opaque_glass)} 个玻璃节点为不透明材质')
    if lod_groups:
        issues.append(f'{len(lod_groups)} 处不同 LOD 家族被同组处理')
    if bad_uv:
        issues.append(f'{len(bad_uv)} 处贴图缺 UV')
    rows.append(f'| {path.stem} | {len(meshes)} | {floors}/{walls}/{ceilings} | {frames}/{leaves} | {windows}/{len(glasses)} | {low}/{len(sizes)} | {"；".join(issues) or "静态检查未发现上述异常"} |')
    if lod_groups or opaque_glass or bad_uv:
        details.append(f'### {path.stem}\n\n' + '\n'.join('- ' + value for value in lod_groups + ['不透明玻璃: ' + ', '.join(opaque_glass)] * bool(opaque_glass) + ['缺 UV: ' + ', '.join(bad_uv)] * bool(bad_uv)))
report = '# 示例房间结构与观感静态检查\n\n日期：2026-10-11。只读检查 22 个 GLB，不修改模型。\n\n计数按网格节点，不代表独立墙面数量；门框与门板数量不必一一对应。低分辨率统计为最长边 ≤512 的内嵌图片，包含小物件贴图，不等于墙面贴图低清。玻璃不透明须结合 Unity 材质确认是否导出丢失透明性。未做逐三角形封闭性或逐房间画面验收，不能以存在墙节点证明墙体无洞。\n\n| 房间 | 网格 | 地板/墙及附件/顶面 | 门框/门板 | 窗框/玻璃 | ≤512 图片/可读图片 | 发现 |\n|---|---:|---:|---:|---:|---:|---|\n' + '\n'.join(rows) + '\n\n## 具体节点\n\n' + '\n\n'.join(details)
(root / 'docs/room-integrity-audit.md').write_text(report + '\n', encoding='utf-8')
print(report)
