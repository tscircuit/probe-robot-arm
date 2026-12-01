import {loadCadJSON} from './cad-json.js';

export async function loadMesh(assets) {
  const [parent, compact] = await Promise.all([
    loadCadJSON('downloads/rigid-base2/mesh.json', true),
    loadCadJSON(assets + 'mesh.json', true),
  ]);
  const previous = new Map(parent.map(part => [part.name, part]));
  return compact.map(part => {
    if (part.vertices) return part;
    const {translation, ...metadata} = part;
    const source = previous.get(part.name);
    const [dx, dy, dz] = translation;
    const vertices = dx || dy || dz
      ? source.vertices.map(([x,y,z]) => [x + dx, y + dy, z + dz])
      : source.vertices;
    return {...metadata, vertices, triangles: source.triangles};
  });
}
