# SPDX-License-Identifier: GPL-3.0-or-later
"""Experimental ACT post-export pass for Blender binary FBX (7400/7500).

Only merge static Mesh Geometry records from the same source mesh, with equal
exported geometry and equal per-polygon material indices. Model/material links
and all non-geometry property bytes are preserved. Restore the original Mesh ID
name on a fully merged group when unambiguous. No Blender API dependency.
"""
from collections import Counter, defaultdict
from dataclasses import dataclass, field
import hashlib
import os
from pathlib import Path
import struct
import tempfile
import zlib

MAGIC = b'Kaydara FBX Binary  \x00\x1a\x00'
FOOT = bytes.fromhex('fabcab09d0c8d466b176fb831cf7267e')
TAIL = bytes.fromhex('f85a8c6adef5d97eece90ce3758f290b')


class UnsupportedFBX(ValueError):
    pass


def require(test, message):
    if not test:
        raise UnsupportedFBX(message)


@dataclass
class Node:
    name: bytes
    count: int
    props: object
    children: list = field(default_factory=list)
    sentinel: bool = False

    def child(self, name):
        matches = [n for n in self.children if n.name == name]
        require(len(matches) == 1, 'Missing or repeated ' + repr(name))
        return matches[0]

    def values(self):
        """Decode only scalar records needed for the connection graph."""
        buf = self.props
        pos = 0
        result = []
        for _ in range(self.count):
            tag = bytes(buf[pos:pos+1])
            pos += 1
            if tag in (b'I', b'L'):
                fmt = '<i' if tag == b'I' else '<q'
                result.append(struct.unpack_from(fmt, buf, pos)[0])
                pos += struct.calcsize(fmt)
            elif tag == b'S':
                length = struct.unpack_from('<I', buf, pos)[0]
                pos += 4
                require(pos + length <= len(buf), 'Truncated string')
                result.append(bytes(buf[pos:pos+length]))
                pos += length
            else:
                raise UnsupportedFBX('Unsupported scalar tag: ' + repr(tag))
        require(pos == len(buf), 'Unexpected scalar bytes')
        return result


def scalar(*values):
    # Connections and object IDs use int64. Counts are written separately.
    return b''.join(b'L' + struct.pack('<q', v) if isinstance(v, int)
                    else b'S' + struct.pack('<I', len(v)) + v for v in values)


def set_count(node, value):
    require(node.count == 1 and bytes(node.props[:1]) == b'I' and value >= 0,
            'Unexpected Definitions count')
    node.props = b'I' + struct.pack('<i', value)


def int_array(node):
    p = node.props
    require(node.count == 1 and bytes(p[:1]) == b'i' and len(p) >= 13,
            'Unsupported material/topology array')
    length, encoding, size = struct.unpack_from('<III', p, 1)
    require(size == len(p) - 13 and encoding in (0, 1), 'Invalid array header')
    if encoding:
        dec = zlib.decompressobj()
        raw = dec.decompress(p[13:], length * 4 + 1)
        require(dec.eof and not dec.unused_data and not dec.unconsumed_tail,
                'Invalid compressed array')
    else:
        raw = p[13:]
    require(len(raw) == length * 4, 'Invalid array length')
    return raw


class Document:
    def __init__(self, version, roots):
        self.version = version
        self.roots = roots
        self.header = struct.Struct('<IIIB' if version < 7500 else '<QQQB')
        self.zero = bytes(self.header.size)

    def root(self, name):
        return Node(b'', 0, b'', self.roots).child(name)

    @classmethod
    def read(cls, data):
        require(data.startswith(MAGIC) and len(data) >= 27, 'Not binary FBX')
        version = struct.unpack_from('<I', data, len(MAGIC))[0]
        require(version in (7400, 7500), 'Unsupported FBX version')
        doc = cls(version, [])
        view = memoryview(data)
        size = doc.header.size

        def read_list(pos, limit, depth=0):
            require(depth < 128, 'FBX nesting too deep')
            out = []
            while pos < limit:
                require(pos + size <= limit, 'Truncated node header')
                if view[pos:pos+size] == doc.zero:
                    return out, pos + size, True
                end, count, prop_size, nlen = doc.header.unpack_from(view, pos)
                begin = pos + size
                start = begin + nlen
                props_end = start + prop_size
                require(nlen and props_end <= end <= limit, 'Invalid node offset')
                name = bytes(view[begin:start])
                children, sentinel = [], False
                if props_end != end:
                    children, next_pos, sentinel = read_list(props_end, end, depth + 1)
                    require(next_pos == end and sentinel, 'Invalid child sentinel')
                out.append(Node(name, count, view[start:props_end], children, sentinel))
                pos = end
            return out, pos, False

        roots, pos, terminated = read_list(len(MAGIC) + 4, len(data))
        require(terminated, 'Missing root sentinel')
        # Accept the exact stock Blender footer; rebuild only its alignment.
        pad = 16 - ((pos + len(FOOT) + 4) % 16)
        expected = FOOT + bytes(4 + pad) + struct.pack('<I', version) + bytes(120) + TAIL
        require(view[pos:] == expected, 'Unsupported FBX footer')
        doc.roots = roots
        return doc

    def write(self, stream):
        def size(n):
            return (self.header.size + len(n.name) + len(n.props)
                    + sum(size(c) for c in n.children)
                    + (len(self.zero) if n.sentinel else 0))

        def node(n):
            stream.write(self.header.pack(stream.tell() + size(n), n.count,
                                          len(n.props), len(n.name)))
            stream.write(n.name)
            stream.write(n.props)
            for child in n.children:
                node(child)
            if n.sentinel:
                stream.write(self.zero)

        stream.write(MAGIC + struct.pack('<I', self.version))
        for n in self.roots:
            node(n)
        stream.write(self.zero + FOOT + bytes(4))
        stream.write(bytes(16 - stream.tell() % 16))
        stream.write(struct.pack('<I', self.version) + bytes(120) + TAIL)


def source_groups(objects):
    """Snapshot object names, source Mesh identities and exact names before preparation."""
    names = defaultdict(list)
    for obj in objects:
        if obj.type == 'MESH' and obj.data is not None:
            names[obj.name].append((obj.data.as_pointer(), obj.data.name))
    groups = {name: ids[0] for name, ids in names.items() if len(ids) == 1}
    counts = Counter(groups.values())
    return {name: group for name, group in groups.items() if counts[group] > 1}


def record_signature(node):
    """Hash raw payload, retaining even unknown attributes and child ordering."""
    h = hashlib.sha256()
    h.update(struct.pack('<IQQ?', len(node.name), node.count, len(node.props), node.sentinel))
    h.update(node.name)
    h.update(node.props)
    for child in node.children:
        h.update(record_signature(child))
    return h.digest()


def geometry_signature(geometry):
    layers = [n for n in geometry.children if n.name == b'LayerElementMaterial']
    require(len(layers) <= 1, 'Multiple material layers')
    require(not any(n.name in (b'LayerElementShape', b'Shape') for n in geometry.children),
            'Shape data')
    h = hashlib.sha256()
    maximum = -1
    for n in geometry.children:
        if n.name != b'LayerElementMaterial':
            h.update(record_signature(n))
            continue
        require(n.values() == [0], 'Unsupported material layer index')
        mapping = n.child(b'MappingInformationType').values()
        require(n.child(b'ReferenceInformationType').values() == [b'IndexToDirect'],
                'Unsupported material reference mode')
        raw = int_array(n.child(b'Materials'))
        require(len(raw) > 0, 'Empty material indices')
        first = struct.unpack_from('<i', raw)[0]
        if mapping == [b'AllSame']:
            require(len(raw) == 4, 'Invalid AllSame indices')
            maximum = first
            canonical = b'constant' + struct.pack('<i', first)
        elif mapping == [b'ByPolygon']:
            polygon_raw = int_array(geometry.child(b'PolygonVertexIndex'))
            face_count = sum(i[0] < 0 for i in struct.iter_unpack('<i', polygon_raw))
            require(face_count * 4 == len(raw), 'Invalid ByPolygon indices')
            minimum = maximum = first
            for (i,) in struct.iter_unpack('<i', raw):
                minimum, maximum = min(minimum, i), max(maximum, i)
            require(minimum >= 0, 'Negative material index')
            canonical = (b'constant' + struct.pack('<i', first) if minimum == maximum
                         else b'per-face' + hashlib.sha256(raw).digest())
        else:
            raise UnsupportedFBX('Unsupported material mapping')
        require(first >= 0 and maximum >= 0, 'Negative material index')
        # AllSame and a constant ByPolygon array are semantically equivalent.
        # No reordering, deduplication or removal of Model material connections.
        h.update(b'LayerElementMaterial' + canonical)
        for c in n.children:
            if c.name not in (b'MappingInformationType', b'Materials'):
                h.update(record_signature(c))
    return h.digest(), maximum


def optimize_document(doc, groups):
    objects = doc.root(b'Objects')
    connections = doc.root(b'Connections')
    by_id, model_names, meshes = {}, {}, {}
    for obj in objects.children:
        # Stock FBX object header: int64 ID, string name, string type.
        values = obj.values()
        require(len(values) >= 3 and isinstance(values[0], int), 'Invalid object header')
        uid = values[0]
        require(uid not in by_id, 'Duplicate FBX object ID')
        by_id[uid] = obj
        if obj.name == b'Model' and values[2] == b'Mesh':
            model_names[uid] = values[1].split(b'\x00\x01', 1)[0].decode('utf-8')
        if obj.name == b'Geometry' and values[2] == b'Mesh':
            require(len(values) == 3, 'Unexpected Mesh Geometry header')
            meshes[uid] = obj
    before = len(meshes)
    name_counts = Counter(model_names.values())
    incoming, outgoing = defaultdict(list), defaultdict(list)
    for c in connections.children:
        require(c.name == b'C', 'Unknown connection record')
        values = c.values()
        require(len(values) >= 3 and isinstance(values[1], int) and isinstance(values[2], int),
                'Invalid connection')
        outgoing[values[1]].append((c, values))
        incoming[values[2]].append((c, values))

    def model_group(mid):
        name = model_names.get(mid)
        return groups.get(name) if name and name_counts[name] == 1 else None

    source_meshes, candidates, replacement = defaultdict(set), {}, {}
    exported_names = defaultdict(set)
    skips = Counter()
    for uid, geom in meshes.items():
        links = outgoing[uid]
        group_ids = {model_group(v[2]) for _, v in links}
        for group in group_ids - {None}:
            source_meshes[group].add(uid)
        for _, v in links:
            group = model_group(v[2])
            if group is not None:
                exported_names[group].add(model_names[v[2]])
        if not group_ids - {None}:
            continue
        if (len(group_ids) != 1 or None in group_ids or incoming[uid]
                or not links or any(v[0] != b'OO' or len(v) != 3 for _, v in links)):
            skips['dependent or ambiguous geometry'] += 1
            continue
        group = next(iter(group_ids))
        try:
            sig, maximum = geometry_signature(geom)
            for _, v in links:
                mid = v[2]
                geometry_links = [x for _, x in incoming[mid]
                                  if x[1] in by_id and by_id[x[1]].name == b'Geometry']
                require(len(geometry_links) == 1, 'Multiple geometries on Model')
                material_links = [x for _, x in incoming[mid]
                                  if x[1] in by_id and by_id[x[1]].name == b'Material']
                require(all(x[0] == b'OO' and len(x) == 3 for x in material_links),
                        'Unsupported material connections')
                require(len({x[1] for x in material_links}) == len(material_links),
                        'Repeated FBX material connection')
                require(maximum < len(material_links) and (maximum >= 0 or not material_links),
                        'Material indices outside Model slots')
        except (UnsupportedFBX, struct.error, zlib.error) as exc:
            skips[str(exc)] += 1
            continue
        key = (group, sig)
        owner = candidates.setdefault(key, uid)
        if owner != uid:
            replacement[uid] = owner

    if replacement:
        # Change only Geometry->Model connection IDs. Every material connection
        # stays in its original position with its original source and target.
        for old, new in replacement.items():
            for c, v in outgoing[old]:
                c.props = scalar(v[0], new, v[2])
        objects.children[:] = [n for n in objects.children
                               if n.name != b'Geometry' or n.values()[0] not in replacement]
        definitions = doc.root(b'Definitions')
        count = definitions.child(b'Count')
        set_count(count, count.values()[0] - len(replacement))
        matches = [n for n in definitions.children if n.name == b'ObjectType'
                   and n.values() == [b'Geometry']]
        require(len(matches) == 1, 'Missing Geometry definition')
        count = matches[0].child(b'Count')
        set_count(count, count.values()[0] - len(replacement))

    # Restore the source datablock name only after a complete, actual merge.
    # Never strip numeric suffixes: they may be legitimate source names.
    # Leave split/unsupported groups and unrelated geometry names alone.
    remaining = {uid: geom for uid, geom in meshes.items() if uid not in replacement}
    remaining_names = Counter(geom.values()[1] for geom in remaining.values())
    merged_owners = set(replacement.values())
    renamed = 0
    for group, ids in source_meshes.items():
        survivors = {replacement.get(uid, uid) for uid in ids}
        if len(survivors) != 1:
            continue
        uid = next(iter(survivors))
        if uid not in merged_owners:
            continue
        geom = remaining[uid]
        old_name = geom.values()[1]
        suffix = b'\x00\x01Geometry'
        if not old_name.endswith(suffix):
            continue
        desired = group[1].encode('utf-8') + suffix
        if desired == old_name or remaining_names[desired]:
            continue
        # Only the name field of the surviving Geometry header changes.
        # Connections reference its numeric UID, which remains unchanged.
        geom.props = scalar(uid, desired, b'Mesh')
        remaining_names[old_name] -= 1
        remaining_names[desired] += 1
        renamed += 1

    split = [g for g, ids in source_meshes.items()
             if len({replacement.get(uid, uid) for uid in ids}) > 1]
    return {'before': before, 'after': before - len(replacement),
            'merged': len(replacement), 'renamed': renamed, 'split_groups': len(split),
            'split_objects': sorted(n for g in split for n in exported_names[g]),
            'skips': dict(skips)}


def optimize_file(filepath, groups):
    """Atomic rewrite. If anything fails, caller retains the original FBX."""
    path = Path(filepath)
    doc = Document.read(path.read_bytes())
    result = optimize_document(doc, groups)
    if not result['merged']:
        return result
    fd, temp = tempfile.mkstemp(prefix='.act-fbx-', suffix='.tmp', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as stream:
            doc.write(stream)
        # Validate the new structure before replacing a successful export.
        checked = Document.read(Path(temp).read_bytes())
        require(sum(n.name == b'Geometry' and n.values()[2] == b'Mesh'
                    for n in checked.root(b'Objects').children) == result['after'],
                'Geometry count mismatch after rewrite')
        require([record_signature(n) for n in checked.roots] ==
                [record_signature(n) for n in doc.roots], 'FBX rewrite verification failed')
        del checked
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)
    return result
