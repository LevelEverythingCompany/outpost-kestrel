# Outpost Kestrel. Copyright (C) 2026 The Level Everything Company.
# SPDX-License-Identifier: GPL-3.0-or-later  (see LICENSE)
"""Turn a fragmented MP4 (as Chrome's recorder writes it) into a plain one: full length, seek index, plays anywhere."""
import struct, sys

src, dst = sys.argv[1], sys.argv[2]
d = open(src, "rb").read()


def boxes(s, e):
    i = s
    while i < e:
        size, typ = struct.unpack(">I4s", d[i:i + 8])
        h = 8
        if size == 1:
            size = struct.unpack(">Q", d[i + 8:i + 16])[0]
            h = 16
        elif size == 0:
            size = e - i
        yield typ.decode("latin1"), i, size, h
        i += size


def find(s, e, name):
    return next((b for b in boxes(s, e) if b[0] == name), None)


def box(name, payload):
    return struct.pack(">I4s", 8 + len(payload), name.encode()) + payload


def full(name, version, flags, payload):
    return box(name, struct.pack(">I", (version << 24) | flags) + payload)


top = list(boxes(0, len(d)))
ftyp = next(b for b in top if b[0] == "ftyp")
moov = next(b for b in top if b[0] == "moov")
mv0, mv1 = moov[1] + moov[3], moov[1] + moov[2]

# defaults per track from trex
trex = {}
mvex = find(mv0, mv1, "mvex")
for t, i, size, h in boxes(mvex[1] + 8, mvex[1] + mvex[2]):
    if t == "trex":
        tid, desc, dur, sz, fl = struct.unpack(">IIIII", d[i + 12:i + 32])
        trex[tid] = (dur, sz, fl)

# every sample of every track, in file order, grouped in runs (one run = one chunk)
samples = {}   # tid -> list of (size, duration, sync)
chunks = {}    # tid -> list of (bytes, count)
for t, mi, msize, mh in top:
    if t != "moof":
        continue
    for t2, ti, tsize, th in boxes(mi + 8, mi + msize):
        if t2 != "traf":
            continue
        tid = None
        dflt = {}
        for t3, bi, bsize, bh in boxes(ti + 8, ti + tsize):
            p = bi + 8
            vf = struct.unpack(">I", d[p:p + 4])[0]
            ver, flags = vf >> 24, vf & 0xFFFFFF
            q = p + 4
            if t3 == "tfhd":
                tid = struct.unpack(">I", d[q:q + 4])[0]
                q += 4
                base = mi   # default-base-is-moof
                if flags & 0x1:
                    base = struct.unpack(">Q", d[q:q + 8])[0]; q += 8
                if flags & 0x2: q += 4
                if flags & 0x8: dflt["dur"] = struct.unpack(">I", d[q:q + 4])[0]; q += 4
                if flags & 0x10: dflt["size"] = struct.unpack(">I", d[q:q + 4])[0]; q += 4
                if flags & 0x20: dflt["flags"] = struct.unpack(">I", d[q:q + 4])[0]; q += 4
            elif t3 == "trun":
                n = struct.unpack(">I", d[q:q + 4])[0]; q += 4
                off = 0
                if flags & 0x1: off = struct.unpack(">i", d[q:q + 4])[0]; q += 4
                first = None
                if flags & 0x4: first = struct.unpack(">I", d[q:q + 4])[0]; q += 4
                td, ts, tf = trex[tid]
                pos = base + off
                start = pos
                for k in range(n):
                    dur = dflt.get("dur", td); sz = dflt.get("size", ts); fl = dflt.get("flags", tf)
                    if flags & 0x100: dur = struct.unpack(">I", d[q:q + 4])[0]; q += 4
                    if flags & 0x200: sz = struct.unpack(">I", d[q:q + 4])[0]; q += 4
                    if flags & 0x400: fl = struct.unpack(">I", d[q:q + 4])[0]; q += 4
                    if flags & 0x800: raise SystemExit("composition offsets not handled")
                    if k == 0 and first is not None: fl = first
                    samples.setdefault(tid, []).append((sz, dur, not (fl & 0x00010000)))
                    pos += sz
                chunks.setdefault(tid, []).append((d[start:pos], n))


def times(b, i):
    """(version, payload start) of a full box at i."""
    return d[i + 8], i + 12


mvhd = find(mv0, mv1, "mvhd")
ver, p = times(mvhd, mvhd[1])
movie_scale = struct.unpack(">I", d[p + (16 if ver else 8):p + (20 if ver else 12)])[0]


def patch_duration(b, scale_off_v0, scale_off_v1, dur_off_v0, dur_off_v1, value):
    raw = bytearray(d[b[1]:b[1] + b[2]])
    ver = raw[8]
    if ver:
        struct.pack_into(">Q", raw, 12 + dur_off_v1, value)
    else:
        struct.pack_into(">I", raw, 12 + dur_off_v0, value)
    return bytes(raw)


def scale_of(b):
    raw = d[b[1]:b[1] + b[2]]
    return struct.unpack(">I", raw[12 + (16 if raw[8] else 8):][:4])[0]


track_ids, total_movie = [], 0
traks = [b for b in boxes(mv0, mv1) if b[0] == "trak"]


def build_moov(chunk_offsets):
    global total_movie
    out_traks = []
    longest = 0
    for tb in traks:
        t0, t1 = tb[1] + 8, tb[1] + tb[2]
        tkhd = find(t0, t1, "tkhd")
        raw = d[tkhd[1]:tkhd[1] + tkhd[2]]
        tid = struct.unpack(">I", raw[12 + (16 if raw[8] else 8):][:4])[0]
        mdia = find(t0, t1, "mdia")
        a0, a1 = mdia[1] + 8, mdia[1] + mdia[2]
        mdhd = find(a0, a1, "mdhd")
        media_scale = scale_of(mdhd)
        ss = samples.get(tid, [])
        media_dur = sum(s[1] for s in ss)
        movie_dur = media_dur * movie_scale // media_scale
        longest = max(longest, movie_dur)
        minf = find(a0, a1, "minf")
        n0, n1 = minf[1] + 8, minf[1] + minf[2]
        stbl = find(n0, n1, "stbl")
        stsd = find(stbl[1] + 8, stbl[1] + stbl[2], "stsd")
        # stts: runs of equal durations
        runs = []
        for s in ss:
            if runs and runs[-1][1] == s[1]: runs[-1][0] += 1
            else: runs.append([1, s[1]])
        stts = full("stts", 0, 0, struct.pack(">I", len(runs)) + b"".join(struct.pack(">II", c, v) for c, v in runs))
        stsz = full("stsz", 0, 0, struct.pack(">II", 0, len(ss)) + b"".join(struct.pack(">I", s[0]) for s in ss))
        ch = chunks.get(tid, [])
        stsc_rows = []
        for idx, (_, n) in enumerate(ch, 1):
            if not stsc_rows or stsc_rows[-1][1] != n: stsc_rows.append((idx, n))
        stsc = full("stsc", 0, 0, struct.pack(">I", len(stsc_rows)) + b"".join(struct.pack(">III", f, n, 1) for f, n in stsc_rows))
        offs = chunk_offsets.get(tid, [0] * len(ch))
        stco = full("co64", 0, 0, struct.pack(">I", len(offs)) + b"".join(struct.pack(">Q", o) for o in offs))
        parts = [d[stsd[1]:stsd[1] + stsd[2]], stts]
        if not all(s[2] for s in ss):
            sync = [i for i, s in enumerate(ss, 1) if s[2]]
            parts.append(full("stss", 0, 0, struct.pack(">I", len(sync)) + b"".join(struct.pack(">I", i) for i in sync)))
        parts += [stsc, stsz, stco]
        new_stbl = box("stbl", b"".join(parts))
        new_minf = box("minf", b"".join(new_stbl if b[0] == "stbl" else d[b[1]:b[1] + b[2]] for b in boxes(n0, n1)))
        new_mdia = box("mdia", b"".join(
            new_minf if b[0] == "minf" else patch_duration(b, 8, 16, 12, 20, media_dur) if b[0] == "mdhd" else d[b[1]:b[1] + b[2]]
            for b in boxes(a0, a1)))
        new_trak = box("trak", b"".join(
            new_mdia if b[0] == "mdia" else patch_duration(b, 0, 0, 16, 24, movie_dur) if b[0] == "tkhd" else d[b[1]:b[1] + b[2]]
            for b in boxes(t0, t1) if b[0] != "edts"))
        out_traks.append(new_trak)
    total_movie = longest
    new_mvhd = patch_duration(mvhd, 8, 16, 12, 20, longest)
    return box("moov", new_mvhd + b"".join(out_traks))


# chunks go into one mdat in file order, interleaved the way they were recorded
order = []
for t, mi, msize, mh in top:
    pass
seq = []   # (tid, index) in recorded order
counters = {}
for t, mi, msize, mh in top:
    if t != "moof":
        continue
    for t2, ti, tsize, th in boxes(mi + 8, mi + msize):
        if t2 == "traf":
            tfhd = find(ti + 8, ti + tsize, "tfhd")
            tid = struct.unpack(">I", d[tfhd[1] + 12:tfhd[1] + 16])[0]
            k = counters.get(tid, 0)
            if k < len(chunks.get(tid, [])):
                seq.append((tid, k))
            counters[tid] = k + 1

head = d[ftyp[1]:ftyp[1] + ftyp[2]]
moov_size = len(build_moov({}))
mdat_header = 16   # 64-bit size header, safe for any length
pos = len(head) + moov_size + mdat_header
offsets = {}
for tid, k in seq:
    offsets.setdefault(tid, []).append(pos)
    pos += len(chunks[tid][k][0])
moov_new = build_moov(offsets)
assert len(moov_new) == moov_size
body = b"".join(chunks[tid][k][0] for tid, k in seq)
with open(dst, "wb") as f:
    f.write(head)
    f.write(moov_new)
    f.write(struct.pack(">I4sQ", 1, b"mdat", 16 + len(body)))
    f.write(body)
print("tracks", {t: len(s) for t, s in samples.items()}, "seconds", round(total_movie / movie_scale, 2))
