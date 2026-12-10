export const MAX_BYTES = 32 * 1024 * 1024;
export const MAX_TRIANGLES = 250_000;
const COORDINATE_LIMIT = 1e9;

function checkedMesh(positions, encoding) {
  const min = [Infinity, Infinity, Infinity], max = [-Infinity, -Infinity, -Infinity];
  let degenerate = 0;
  for (let i = 0; i < positions.length; i++) {
    const value = positions[i];
    if (!Number.isFinite(value) || Math.abs(value) > COORDINATE_LIMIT) {
      throw new Error('The STL contains non-finite or excessively large coordinates.');
    }
    const axis = i % 3;
    min[axis] = Math.min(min[axis], value);
    max[axis] = Math.max(max[axis], value);
  }
  for (let i = 0; i < positions.length; i += 9) {
    const ux = positions[i+3]-positions[i], uy = positions[i+4]-positions[i+1], uz = positions[i+5]-positions[i+2];
    const vx = positions[i+6]-positions[i], vy = positions[i+7]-positions[i+1], vz = positions[i+8]-positions[i+2];
    if (Math.hypot(uy*vz-uz*vy, uz*vx-ux*vz, ux*vy-uy*vx) === 0) degenerate++;
  }
  if (degenerate === positions.length / 9) throw new Error('The STL has no usable surface triangles.');
  return {positions, encoding, triangles: positions.length / 9, min, max,
    size: max.map((v, i) => v-min[i]), center: max.map((v, i) => (v+min[i])/2), degenerate};
}

function asciiMesh(buffer) {
  let text;
  try { text = new TextDecoder('utf-8', {fatal: true}).decode(buffer); }
  catch { throw new Error('This is not a valid binary or ASCII STL.'); }
  const lines = text.replace(/^\uFEFF/, '').split(/\r?\n/).map(l => l.trim()).filter(Boolean);
  let cursor = 0, values = [], solids = 0;
  const numeric = '[+-]?(?:\\d+(?:\\.\\d*)?|\\.\\d+)(?:[eE][+-]?\\d+)?';
  const vertex = new RegExp(`^vertex\\s+(${numeric})\\s+(${numeric})\\s+(${numeric})$`, 'i');
  const normal = new RegExp(`^facet\\s+normal\\s+(${numeric})\\s+(${numeric})\\s+(${numeric})$`, 'i');
  const expect = (pattern, message) => {
    const line = lines[cursor++];
    if (line === undefined || !pattern.test(line)) throw new Error(`Malformed ASCII STL: ${message}.`);
    return line;
  };
  while (cursor < lines.length) {
    expect(/^solid(?:\s.*)?$/i, 'expected a solid header');
    solids++;
    while (cursor < lines.length && !/^endsolid(?:\s.*)?$/i.test(lines[cursor])) {
      expect(normal, 'expected a facet normal');
      expect(/^outer\s+loop$/i, 'expected outer loop');
      for (let v = 0; v < 3; v++) {
        const match = expect(vertex, 'expected three vertex coordinates').match(vertex);
        values.push(Number(match[1]), Number(match[2]), Number(match[3]));
      }
      expect(/^endloop$/i, 'expected endloop');
      expect(/^endfacet$/i, 'expected endfacet');
      if (values.length / 9 > MAX_TRIANGLES) throw new Error(`The limit is ${MAX_TRIANGLES.toLocaleString()} triangles.`);
    }
    expect(/^endsolid(?:\s.*)?$/i, 'missing endsolid');
  }
  if (!solids || !values.length) throw new Error('The STL contains no triangles.');
  return checkedMesh(new Float32Array(values), 'ASCII STL');
}

export function parseSTL(buffer) {
  if (!(buffer instanceof ArrayBuffer)) throw new Error('Expected file bytes.');
  if (buffer.byteLength > MAX_BYTES) throw new Error('The file exceeds the 32 MiB starter limit.');
  if (!buffer.byteLength) throw new Error('The file is empty.');
  if (buffer.byteLength >= 84) {
    const data = new DataView(buffer), count = data.getUint32(80, true);
    // A binary header can start with "solid". The exact record length disambiguates it.
    if (84 + count * 50 === buffer.byteLength) {
      if (!count) throw new Error('The STL contains no triangles.');
      if (count > MAX_TRIANGLES) throw new Error(`The limit is ${MAX_TRIANGLES.toLocaleString()} triangles.`);
      const positions = new Float32Array(count * 9);
      for (let i = 0; i < count; i++) {
        for (let j = 0; j < 9; j++) positions[i*9+j] = data.getFloat32(84+i*50+12+j*4, true);
      }
      return checkedMesh(positions, 'Binary STL');
    }
  }
  return asciiMesh(buffer);
}
