#!/usr/bin/env python3
"""
Visualisasi.py
Membuat visualisasi HTML jadwal kuliah dari Gabungan_Schedules.csv
Output: Visualisasi.html

Tampilan jadwal: timeline per ruang (posisi & lebar blok = jam mulai & durasi),
header slot 50 menit + kolom istirahat, label konflik spesifik per blok.

UPDATE TERBARU:
- Deteksi konflik berbasis overlap MENIT (bukan exact match jam)
- Tipe ruang (Lab/Kelas) dibaca dari kolom 'Tipe_Ruang', BUKAN ditebak dari
  pola nama (karena kode ruang lab format-nya sama dengan kelas, mis "G1.2")
- Hard#3: Dosen_SKS_Diluar_Range (beban SKS dosen min 12, max 16, hanya teori)
- Soft#2: Perpindahan_Gedung_Lantai (dosen pindah gedung/lantai back-to-back)
"""

import pandas as pd
import html as html_lib
from collections import defaultdict, Counter

# ═══════════════════════════════════════════════════════
# 1. LOAD DATA
# ═══════════════════════════════════════════════════════
CSV_PATH  = r"D:\Berkas UB\SKRIPSI\COATI\Coati_Optimization_University-Course-Schedulling\experiment\Final Eksperimen 3\Skenario 3\jadwal_terbaik_Model1.csv"
HTML_PATH = 'Visualisasi.html'

import os, sys
CSV_PATH = sys.argv[1] if len(sys.argv) > 1 else CSV_PATH
df = pd.read_csv(CSV_PATH)
df['Dosen'] = df['Dosen'].fillna(0).astype(int)

has_sks       = 'SKS'       in df.columns
has_kewajiban = 'Kewajiban' in df.columns
has_room_meta = all(c in df.columns for c in ['Gedung', 'Lantai', 'Tipe_Ruang'])

if not has_room_meta:
    print("⚠ Kolom Gedung/Lantai/Tipe_Ruang tidak lengkap — Hard#3/Soft#2 "
          "berbasis ruang & deteksi Lab/Kelas memakai fallback (kurang akurat)")

# Backward-compat: Menit/Durasi_Menit
if 'Menit' not in df.columns:
    df['Menit'] = 0
    print("⚠ Kolom 'Menit' tidak ditemukan — default ke 0")
df['Menit'] = df['Menit'].fillna(0).astype(int)

DEFAULT_DURATION = 50
if 'Durasi_Menit' not in df.columns:
    df['Durasi_Menit'] = DEFAULT_DURATION
    print(f"⚠ Kolom 'Durasi_Menit' tidak ditemukan — default ke {DEFAULT_DURATION}")
df['Durasi_Menit'] = df['Durasi_Menit'].fillna(DEFAULT_DURATION).astype(int)

# Fallback Tipe_Ruang jika kolom tidak ada (tebak dari pola nama, kurang akurat)
if 'Tipe_Ruang' not in df.columns:
    df['Tipe_Ruang'] = df['Ruang'].apply(lambda r: 'Lab' if str(r).upper().startswith('LAB') else 'Kelas')

is_lab_room = (df['Tipe_Ruang'] == 'Lab')

# ═══════════════════════════════════════════════════════
# 2. KONSTANTA
# ═══════════════════════════════════════════════════════
DAY_ORDER = {'Mon': 0, 'Tue': 1, 'Wed': 2, 'Thu': 3, 'Fri': 4}
DAY_LABEL = {'Mon': 'Senin', 'Tue': 'Selasa', 'Wed': 'Rabu',
             'Thu': 'Kamis', 'Fri': 'Jumat'}
LECTURE_END_MIN = 16 * 60
PRACT_END_MIN   = 18 * 60
MIN_DOSEN_SKS   = 12
MAX_DOSEN_SKS   = 16

HEAVY_TOTAL = int(df['Heavy_Total'].iloc[0]) if len(df) else 0
LIGHT_TOTAL = int(df['Light_Total'].iloc[0]) if len(df) else 0
IS_FEASIBLE = bool(df['Feasible'].iloc[0])   if len(df) else False


# ═══════════════════════════════════════════════════════
# 3. HELPER: overlap waktu
# ═══════════════════════════════════════════════════════
def time_overlap(h1, m1, dur1, h2, m2, dur2):
    s1 = h1 * 60 + m1
    s2 = h2 * 60 + m2
    return s1 < s2 + dur2 and s2 < s1 + dur1

def fmt_time(h, m):
    return f"{h:02d}:{m:02d}"


# ═══════════════════════════════════════════════════════
# 4. DETEKSI PELANGGARAN
# ═══════════════════════════════════════════════════════
violations = []

def add_v(row, tipe, pelanggaran, detail):
    sks_val       = int(row['SKS'])       if has_sks       else 'N/A'
    kewajiban_val = int(row['Kewajiban']) if has_kewajiban else 'N/A'
    violations.append({
        'idx'        : row.name,          # index baris df -> dipakai untuk menandai blok di timeline
        'kode_mk'    : str(row['Kode_MK']),
        'nama_mk'    : str(row['Nama_MK']),
        'dosen'      : int(row['Dosen']),
        'hari'       : str(row['Hari']),
        'jam'        : int(row['Jam']),
        'menit'      : int(row['Menit']),
        'jenis'      : str(row['Jenis']),
        'ruang'      : str(row['Ruang']),
        'sks'        : sks_val,
        'kewajiban'  : kewajiban_val,
        'tipe'       : tipe,
        'pelanggaran': pelanggaran,
        'detail'     : detail,
    })

# 4a. Ruang_Bentrok — overlap durasi
for (hari, ruang), grp in df.groupby(['Hari', 'Ruang']):
    rows_list = list(grp.itertuples())
    for i in range(len(rows_list)):
        for j in range(i + 1, len(rows_list)):
            a, b = rows_list[i], rows_list[j]
            if time_overlap(a.Jam, a.Menit, a.Durasi_Menit, b.Jam, b.Menit, b.Durasi_Menit):
                end_a = a.Jam * 60 + a.Menit + a.Durasi_Menit
                end_b = b.Jam * 60 + b.Menit + b.Durasi_Menit
                detail = (f"Ruang {ruang} dipakai bersamaan: "
                          f"{fmt_time(a.Jam,a.Menit)}-{fmt_time(end_a//60,end_a%60)} "
                          f"vs {fmt_time(b.Jam,b.Menit)}-{fmt_time(end_b//60,end_b%60)} di {DAY_LABEL[hari]}")
                add_v(df.loc[a.Index], 'Hard', 'Ruang_Bentrok', detail)
                add_v(df.loc[b.Index], 'Hard', 'Ruang_Bentrok', detail)

# 4b. Dosen_Bentrok — overlap durasi, SEMUA tipe sesi (lecture & practicum)
# sesuai Hard#5: praktikum tidak boleh bentrok dgn jadwal teori dosen
for (hari, dosen), grp in df.groupby(['Hari', 'Dosen']):
    rows_list = list(grp.itertuples())
    for i in range(len(rows_list)):
        for j in range(i + 1, len(rows_list)):
            a, b = rows_list[i], rows_list[j]
            if time_overlap(a.Jam, a.Menit, a.Durasi_Menit, b.Jam, b.Menit, b.Durasi_Menit):
                detail = (f"Dosen {dosen} bentrok waktu: "
                          f"{fmt_time(a.Jam,a.Menit)} ({a.Jenis}) vs "
                          f"{fmt_time(b.Jam,b.Menit)} ({b.Jenis}) di {DAY_LABEL[hari]}")
                add_v(df.loc[a.Index], 'Hard', 'Dosen_Bentrok', detail)
                add_v(df.loc[b.Index], 'Hard', 'Dosen_Bentrok', detail)

# 4c. Diluar Waktu
for _, row in df.iterrows():
    start_min = int(row['Jam']) * 60 + int(row['Menit'])
    end_min   = start_min + int(row['Durasi_Menit'])
    if row['Jenis'] == 'lecture' and end_min > LECTURE_END_MIN:
        add_v(row, 'Hard', 'Diluar_Waktu',
              f"Lecture {fmt_time(row['Jam'],row['Menit'])}-{fmt_time(end_min//60,end_min%60)} "
              f"melebihi batas {LECTURE_END_MIN//60:02d}:{LECTURE_END_MIN%60:02d}")
    elif row['Jenis'] == 'practicum' and end_min > PRACT_END_MIN:
        add_v(row, 'Hard', 'Diluar_Waktu',
              f"Praktikum {fmt_time(row['Jam'],row['Menit'])}-{fmt_time(end_min//60,end_min%60)} "
              f"melebihi batas {PRACT_END_MIN//60:02d}:{PRACT_END_MIN%60:02d}")

# 4d. Lecture Pakai Lab — pakai kolom Tipe_Ruang, bukan tebak nama
for idx, row in df.iterrows():
    if row['Jenis'] == 'lecture' and is_lab_room.loc[idx]:
        add_v(row, 'Hard', 'Lecture_Pakai_Lab',
              'Sesi lecture menggunakan ruang lab: %s' % row['Ruang'])

# 4e. Praktikum Tanpa Lab — pakai kolom Tipe_Ruang
for idx, row in df.iterrows():
    if row['Jenis'] == 'practicum' and not is_lab_room.loc[idx]:
        add_v(row, 'Hard', 'Praktikum_Tanpa_Lab',
              'Sesi praktikum tidak menggunakan lab: %s' % row['Ruang'])

# 4f. Hard#3 — Dosen_SKS_Diluar_Range (hanya SKS dari sesi lecture, per dosen)
lec_only = df[df['Jenis'] == 'lecture']
dosen_lecture_count = lec_only.groupby('Dosen').size()   # 1 baris = 1 sesi = 1 SKS teori
for dosen, total_sks in dosen_lecture_count.items():
    if total_sks < MIN_DOSEN_SKS or total_sks > MAX_DOSEN_SKS:
        dosen_rows = lec_only[lec_only['Dosen'] == dosen]
        keterangan = (f"kurang ({total_sks} < {MIN_DOSEN_SKS})" if total_sks < MIN_DOSEN_SKS
                      else f"lebih ({total_sks} > {MAX_DOSEN_SKS})")
        for _, row in dosen_rows.iterrows():
            add_v(row, 'Hard', 'Dosen_SKS_Diluar_Range',
                  f"Dosen {dosen} total SKS teori = {total_sks}, {keterangan}")

# 4g. Soft#1 — Prioritas MK
HAS_PRIORITAS = 'Prioritas' in df.columns
if HAS_PRIORITAS:
    mk_prio = df[['Kode_MK', 'Nama_MK', 'Prodi', 'Prioritas']].drop_duplicates('Kode_MK')
    for _, row_p in mk_prio.iterrows():
        prio = int(row_p['Prioritas'])
        if prio > 0:
            lec_sample = df[(df['Kode_MK'] == row_p['Kode_MK']) & (df['Jenis'] == 'lecture')]
            if len(lec_sample) == 0:
                lec_sample = df[df['Kode_MK'] == row_p['Kode_MK']]
            for _, s_row in lec_sample.iterrows():
                add_v(s_row, 'Soft', 'Prioritas_MK',
                      'Prioritas MK = %d (kontribusi soft penalty: %d)' % (prio, prio))

# 4h. Soft#2 — Perpindahan_Gedung_Lantai (hanya jika room metadata tersedia)
if has_room_meta:
    for (dosen, hari), grp in lec_only.groupby(['Dosen', 'Hari']):
        grp_sorted = grp.sort_values(by=['Jam', 'Menit'])
        rows_list = list(grp_sorted.itertuples())
        for i in range(len(rows_list) - 1):
            a, b = rows_list[i], rows_list[i + 1]
            if a.Gedung != b.Gedung or a.Lantai != b.Lantai:
                detail = (f"Dosen {dosen} pindah dari {a.Ruang} (Gedung {a.Gedung} Lt.{a.Lantai}) "
                          f"ke {b.Ruang} (Gedung {b.Gedung} Lt.{b.Lantai}) "
                          f"antara {fmt_time(a.Jam,a.Menit)} dan {fmt_time(b.Jam,b.Menit)} di {DAY_LABEL[hari]}")
                add_v(df.loc[a.Index], 'Soft', 'Perpindahan_Gedung_Lantai', detail)
                add_v(df.loc[b.Index], 'Soft', 'Perpindahan_Gedung_Lantai', detail)

viol_counts   = Counter(v['pelanggaran'] for v in violations)
hard_detected = sum(c for v, c in viol_counts.items()
                    if any(x['tipe'] == 'Hard' and x['pelanggaran'] == v for x in violations))
soft_detected = sum(c for v, c in viol_counts.items()
                    if any(x['tipe'] == 'Soft' and x['pelanggaran'] == v for x in violations))


# ═══════════════════════════════════════════════════════
# 5. DATA TIMELINE (posisi blok proporsional terhadap menit)
# ═══════════════════════════════════════════════════════
import re

SLOT_LEN     = 50      # panjang 1 slot (menit) untuk garis bantu header
PX_PER_MIN   = 2.2     # skala horizontal timeline
LANE_H       = 84      # tinggi 1 lajur blok (px); sesi yang tumpang tindih ditumpuk ke bawah
ISTIRAHAT    = None    # None = deteksi otomatis; atau isi manual, mis. (12*60, 12*60 + 50)

# Pelanggaran per baris df (bukan per (hari, jam, ruang) agar 2 sesi di slot sama tidak tertukar)
viol_by_idx = defaultdict(set)
for v in violations:
    viol_by_idx[v['idx']].add((v['tipe'], v['pelanggaran']))

TAG_LABEL = {
    'Ruang_Bentrok'         : 'BENTROK RUANG',
    'Dosen_Bentrok'         : 'BENTROK DOSEN',
    'Diluar_Waktu'          : 'LEWAT JAM',
    'Lecture_Pakai_Lab'     : 'TEORI DI LAB',
    'Praktikum_Tanpa_Lab'   : 'PRAKTIKUM NON-LAB',
    'Dosen_SKS_Diluar_Range': 'SKS DOSEN',
}
CLASH_TYPES = {'Ruang_Bentrok', 'Dosen_Bentrok'}

df['_start'] = df['Jam'].astype(int) * 60 + df['Menit'].astype(int)
df['_end']   = df['_start'] + df['Durasi_Menit'].astype(int)

DAY_START = min(7 * 60, (int(df['_start'].min()) // 60) * 60) if len(df) else 7 * 60
DAY_END   = max(PRACT_END_MIN, -(-int(df['_end'].max()) // 60) * 60) if len(df) else PRACT_END_MIN
DAY_SPAN  = DAY_END - DAY_START

def detect_break():
    """Cari rentang kosong terpanjang (tanpa sesi di hari mana pun) antara 10:00-14:00."""
    if ISTIRAHAT:
        return ISTIRAHAT
    used = [False] * (24 * 60)
    for s, t in zip(df['_start'], df['_end']):
        for mnt in range(int(s), min(int(t), 24 * 60)):
            used[mnt] = True
    best, cur_s = None, None
    for mnt in range(10 * 60, 14 * 60 + 1):
        free = mnt < 14 * 60 and not used[mnt]
        if free and cur_s is None:
            cur_s = mnt
        elif not free and cur_s is not None:
            if best is None or mnt - cur_s > best[1] - best[0]:
                best = (cur_s, mnt)
            cur_s = None
    return best if best and best[1] - best[0] >= 30 else None

BREAK = detect_break()

def build_slots():
    """Slot 50 menit mulai DAY_START; slot yang menabrak istirahat dipotong lalu dilanjut setelahnya."""
    slots, t, n = [], DAY_START, 1
    while t < DAY_END:
        if BREAK and BREAK[0] <= t < BREAK[1]:
            slots.append(('break', BREAK[0], BREAK[1]))
            t = BREAK[1]
            continue
        end = t + SLOT_LEN          # slot terakhir dibiarkan utuh 50 menit
        if BREAK and t < BREAK[0] < end:
            end = BREAK[0]
        slots.append((n, t, end))
        n, t = n + 1, end
    return slots

SLOTS = build_slots()
DAY_END  = SLOTS[-1][2]           # sumbu waktu berakhir tepat di akhir slot terakhir
DAY_SPAN = DAY_END - DAY_START

def hm(mnt):
    return '%02d:%02d' % (mnt // 60, mnt % 60)

def pct(mnt):
    return (mnt - DAY_START) / DAY_SPAN * 100

# Warna & singkatan prodi (otomatis dari data)
PRODI_PALETTE = ['#0f766e', '#7c3aed', '#c2410c', '#be185d', '#1d4ed8', '#4d7c0f']
prodi_list  = sorted(df['Prodi'].dropna().unique()) if 'Prodi' in df.columns else []
PRODI_COLOR = {p: PRODI_PALETTE[i % len(PRODI_PALETTE)] for i, p in enumerate(prodi_list)}
def prodi_abbr(p):
    caps = ''.join(w[0] for w in str(p).split() if w[:1].isupper())
    return caps or str(p)[:3].upper()

def natural_key(s):
    return [int(x) if x.isdigit() else x.lower() for x in re.split(r'(\d+)', str(s))]

# Metadata ruang (diambil dari kemunculan pertama)
room_meta = {}
for _, r in df.drop_duplicates('Ruang').iterrows():
    room_meta[r['Ruang']] = {
        'tipe'  : r.get('Tipe_Ruang', 'Kelas'),
        'gedung': r['Gedung'] if has_room_meta else '',
        'lantai': r['Lantai'] if has_room_meta else '',
    }
ALL_ROOMS = sorted(room_meta, key=lambda r: (natural_key(room_meta[r]['gedung']),
                                             natural_key(room_meta[r]['lantai']),
                                             natural_key(r)))

def build_blocks(day):
    """Gabungkan sesi berurutan (MK, jenis, dosen, ruang sama & menyambung) jadi 1 blok,
    lalu bagi ke lajur supaya sesi yang bentrok tampil bertumpuk, bukan saling menimpa."""
    out = {}
    day_df = df[df['Hari'] == day].sort_values(['Ruang', '_start'])
    for room, grp in day_df.groupby('Ruang'):
        blocks = []
        for idx, r in grp.iterrows():
            prev = blocks[-1] if blocks else None
            if (prev and prev['kode'] == r['Kode_MK'] and prev['jenis'] == r['Jenis']
                    and prev['dosen'] == int(r['Dosen']) and prev['end'] == r['_start']):
                prev['end'] = int(r['_end'])
                prev['idx'].append(idx)
                prev['n'] += 1
                continue
            blocks.append({'kode': r['Kode_MK'], 'nama': r['Nama_MK'], 'jenis': r['Jenis'],
                           'dosen': int(r['Dosen']), 'prodi': r.get('Prodi', '-'),
                           'sks': r['SKS'] if has_sks else 'N/A',
                           'start': int(r['_start']), 'end': int(r['_end']),
                           'idx': [idx], 'n': 1})
        # pelanggaran gabungan & penempatan lajur
        lanes_end = []
        for b in sorted(blocks, key=lambda x: x['start']):
            b['viol'] = set().union(*(viol_by_idx.get(i, set()) for i in b['idx']))
            for li, le in enumerate(lanes_end):
                if le <= b['start']:
                    b['lane'] = li
                    lanes_end[li] = b['end']
                    break
            else:
                b['lane'] = len(lanes_end)
                lanes_end.append(b['end'])
        out[room] = (blocks, max(1, len(lanes_end)))
    return out

day_blocks = {day: build_blocks(day) for day in DAY_ORDER}

def day_stats(day):
    d = df[df['Hari'] == day]
    idxs = set(d.index)
    clash = sum(1 for i in idxs if any(p in CLASH_TYPES for _, p in viol_by_idx.get(i, ())))
    hard  = sum(1 for i in idxs if any(t == 'Hard' for t, _ in viol_by_idx.get(i, ())))
    return len(d), clash, hard


# ═══════════════════════════════════════════════════════
# 6. HTML BUILDER HELPERS
# ═══════════════════════════════════════════════════════
def e(s):
    return html_lib.escape(str(s))

def render_block(b):
    hard_tags = sorted({p for t, p in b['viol'] if t == 'Hard'},
                       key=lambda p: list(TAG_LABEL).index(p) if p in TAG_LABEL else 99)
    soft_tags = sorted({p for t, p in b['viol'] if t == 'Soft'})
    state = 'hard' if hard_tags else ('soft' if soft_tags else 'ok')
    jenis_lbl = 'Praktikum' if b['jenis'] == 'practicum' else 'Teori'
    dosen_lbl = 'Asisten' if b['jenis'] == 'practicum' else 'D-%d' % b['dosen']
    left  = pct(b['start'])
    width = (b['end'] - b['start']) / DAY_SPAN * 100
    warn  = ''
    if hard_tags:
        warn = '<div class="blk-warn">&#9888; %s</div>' % e(' · '.join(TAG_LABEL.get(p, p) for p in hard_tags))
    elif soft_tags:
        warn = '<div class="blk-note">%s</div>' % e(' · '.join(p.replace('_', ' ') for p in soft_tags))
    tip = '&#10;'.join(e(x) for x in [
        '%s — %s' % (b['kode'], b['nama']),
        '%s %s–%s (%d×%d menit)' % (jenis_lbl, hm(b['start']), hm(b['end']), b['n'],
                                     (b['end'] - b['start']) // b['n']),
        'Dosen: %s | SKS: %s | Prodi: %s' % (dosen_lbl, b['sks'], b['prodi']),
    ] + ['Pelanggaran: ' + ', '.join(sorted(p for _, p in b['viol']))] * bool(b['viol']))
    return (
        '<div class="blk blk-%s jn-%s" style="left:%.4f%%;width:%.4f%%;top:%dpx;--pc:%s" '
        'data-prodi="%s" title="%s">'
        '<div class="blk-top"><span class="blk-jenis">%s</span><span class="blk-time">%s–%s</span></div>'
        '%s'
        '<div class="blk-kode">%s</div>'
        '<div class="blk-nama">%s</div>'
        '<div class="blk-foot"><span class="blk-prodi">%s</span><span>%s</span></div>'
        '</div>'
    ) % (state, b['jenis'], left, width, b['lane'] * LANE_H + 3,
         PRODI_COLOR.get(b['prodi'], '#64748b'), e(b['prodi']), tip,
         jenis_lbl, hm(b['start']), hm(b['end']), warn, e(b['kode']), e(b['nama']),
         e(prodi_abbr(b['prodi'])), e(dosen_lbl))

def render_axis():
    parts = []
    for n, s, t in SLOTS:
        style = 'left:%.4f%%;width:%.4f%%' % (pct(s), (t - s) / DAY_SPAN * 100)
        if n == 'break':
            parts.append('<div class="ax-slot ax-break" style="%s"><b>Istirahat</b>'
                         '<span>%s–%s</span></div>' % (style, hm(s), hm(t)))
        else:
            parts.append('<div class="ax-slot" style="%s"><b>S%d</b><span>%s–%s</span></div>'
                         % (style, n, hm(s), hm(t)))
    return ''.join(parts)

def render_guides():
    parts = []
    for n, s, t in SLOTS:
        if n == 'break':
            parts.append('<div class="gd-break" style="left:%.4f%%;width:%.4f%%"></div>'
                         % (pct(s), (t - s) / DAY_SPAN * 100))
        parts.append('<div class="gd-line" style="left:%.4f%%"></div>' % pct(s))
    for lim, lbl in [(LECTURE_END_MIN, 'batas teori'), (PRACT_END_MIN, 'batas praktikum')]:
        if DAY_START < lim < DAY_END:
            parts.append('<div class="gd-limit" style="left:%.4f%%" data-l="%s"></div>' % (pct(lim), lbl))
    return ''.join(parts)

def render_day_table(day):
    blocks = day_blocks[day]
    track_w = int(DAY_SPAN * PX_PER_MIN)
    rows, last_group = [], None
    for room in ALL_ROOMS:
        meta = room_meta[room]
        group = (meta['gedung'], meta['lantai'])
        if has_room_meta and group != last_group:
            rows.append('<div class="tl-group"><span>Gedung %s &middot; Lantai %s</span></div>' % (e(group[0]), e(group[1])))
            last_group = group
        blks, lanes = blocks.get(room, ([], 1))
        has_conf = any(any(t == 'Hard' for t, _ in b['viol']) for b in blks)
        lab_tag  = '<span class="lab-tag">LAB</span>' if meta['tipe'] == 'Lab' else ''
        rows.append(
            '<div class="tl-row" data-room="%s" data-n="%d" data-conf="%d">'
            '<div class="tl-room">%s%s</div>'
            '<div class="tl-track" style="height:%dpx">%s</div></div>'
            % (e(room), len(blks), int(has_conf), e(room), lab_tag,
               lanes * LANE_H + 6, ''.join(render_block(b) for b in blks)))
    return (
        '<div class="tl-scroll"><div class="tl" style="width:calc(var(--lw) + %dpx)">'
        '<div class="tl-head"><div class="tl-corner">Ruang</div><div class="tl-axis">%s</div></div>'
        '<div class="tl-body"><div class="tl-guides">%s</div>%s</div>'
        '</div></div>'
    ) % (track_w, render_axis(), render_guides(), ''.join(rows))

def render_summary_table():
    types = [
        ('Ruang_Bentrok',          'Hard', '2 kelas overlap waktu di ruang yang sama'),
        ('Dosen_Bentrok',          'Hard', 'Dosen bentrok waktu (lecture/praktikum)'),
        ('Diluar_Waktu',           'Hard', 'Jadwal di luar jam operasional'),
        ('Lecture_Pakai_Lab',      'Hard', 'Kuliah menggunakan ruang lab'),
        ('Praktikum_Tanpa_Lab',    'Hard', 'Praktikum tidak di lab'),
        ('Dosen_SKS_Diluar_Range', 'Hard', f'Beban SKS dosen di luar {MIN_DOSEN_SKS}-{MAX_DOSEN_SKS}'),
    ]
    rows = []
    for ptype, tipe, desc in types:
        count = viol_counts.get(ptype, 0)
        cnt_cls = 'count-zero' if count == 0 else 'count-nonzero'
        badge   = '<span class="badge badge-%s">%s</span>' % (tipe.lower(), tipe)
        ok_icon = '&#9989;' if count == 0 else '&#10060;'
        rows.append(
            '<tr><td>%s</td><td><strong>%s</strong></td><td>%s</td>'
            '<td class="count %s">%s %s</td></tr>' % (badge, e(ptype), e(desc), cnt_cls, ok_icon, count)
        )

    soft_types_meta = [
        ('Prioritas_MK',              'Penalti prioritas per sesi MK'),
        ('Perpindahan_Gedung_Lantai', 'Dosen pindah gedung/lantai back-to-back'),
    ]
    any_soft = False
    for ptype, desc in soft_types_meta:
        if ptype in viol_counts:
            any_soft = True
            count = viol_counts.get(ptype, 0)
            cnt_cls = 'count-zero' if count == 0 else 'count-soft'
            badge   = '<span class="badge badge-soft">Soft</span>'
            ok_icon = '&#10060;' if count > 0 else '&#9989;'
            rows.append(
                '<tr><td>%s</td><td><strong>%s</strong></td>'
                '<td>%s</td>'
                '<td class="count %s">%s %d</td></tr>' % (badge, e(ptype), e(desc), cnt_cls, ok_icon, count)
            )
    if not any_soft:
        rows.append(
            '<tr><td><span class="badge badge-soft">Soft</span></td>'
            '<td><strong>Soft Penalty Score</strong></td>'
            '<td>Total penalti soft constraint (detail tidak terdeteksi dari CSV)</td>'
            '<td class="count count-soft">%d</td></tr>' % LIGHT_TOTAL
        )
    return (
        '<table class="summary-table">'
        '<thead><tr><th>Tipe</th><th>Constraint</th><th>Deskripsi</th><th>Jumlah</th></tr></thead>'
        '<tbody>%s</tbody></table>'
    ) % ''.join(rows)

def render_detail_table():
    if not violations:
        return '<p class="no-viol">&#9989; Tidak ada pelanggaran hard constraint terdeteksi.</p>'
    rows = []
    for v in violations:
        row_cls = 'viol-row-hard' if v['tipe'] == 'Hard' else 'viol-row-soft'
        badge   = '<span class="badge badge-%s">%s</span>' % (v['tipe'].lower(), v['tipe'])
        rows.append(
            '<tr class="%s">'
            '<td>%s</td><td>%s</td><td>%s</td>'
            '<td>%s&nbsp;%02d:%02d</td>'
            '<td>%s</td><td>%s</td><td>%s</td>'
            '<td>%s</td><td>%s</td><td>%s</td>'
            '</tr>' % (
                row_cls,
                e(v['kode_mk']), e(v['nama_mk']), e(v['dosen']),
                e(DAY_LABEL[v['hari']]), v['jam'], v['menit'],
                e(v['sks']), e(v['kewajiban']), e(v['jenis']),
                e(v['pelanggaran']), e(v['detail']), badge
            )
        )
    return (
        '<table class="detail-table" id="detail-table">'
        '<thead><tr>'
        '<th>Kode MK</th><th>Nama MK</th><th>Dosen</th>'
        '<th>Waktu</th><th>SKS</th><th>Kewajiban</th>'
        '<th>Jenis Sesi</th><th>Pelanggaran</th><th>Detail</th><th>Tipe</th>'
        '</tr></thead>'
        '<tbody>%s</tbody></table>'
    ) % ''.join(rows)

def render_day_tabs():
    parts = []
    for day in ['Mon', 'Tue', 'Wed', 'Thu', 'Fri']:
        active = 'active' if day == 'Mon' else ''
        n, clash, _ = day_stats(day)
        dot = '<i class="tab-dot"></i>' if clash else ''
        parts.append(
            '<button class="day-tab %s" onclick="showDay(\'%s\')" id="tab-%s">'
            '%s%s<span class="tab-n">%d sesi</span></button>'
            % (active, day, day, dot, DAY_LABEL[day], n)
        )
    return ''.join(parts)

def render_day_panels():
    parts = []
    brk = ('Istirahat %s–%s' % (hm(BREAK[0]), hm(BREAK[1]))) if BREAK else 'Tanpa jeda istirahat'
    for day in ['Mon', 'Tue', 'Wed', 'Thu', 'Fri']:
        active = 'active' if day == 'Mon' else ''
        n, clash, hard = day_stats(day)
        parts.append(
            '<div class="day-panel %s" id="panel-%s">'
            '<div class="day-head"><h3>Jadwal Hari %s</h3>'
            '<div class="day-chips"><span class="chip">%d sesi</span>'
            '<span class="chip chip-red">%d bentrok</span>'
            '<span class="chip chip-amber">%d melanggar hard</span>'
            '<span class="chip chip-gray">%s</span></div></div>'
            '%s</div>' % (active, day, DAY_LABEL[day], n, clash, hard, brk, render_day_table(day))
        )
    return ''.join(parts)


# ═══════════════════════════════════════════════════════
# 7. CSS
# ═══════════════════════════════════════════════════════
CSS = """
*, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }
body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
       background: #f4f6f9; color: #1a1a2e; font-size: 13px; line-height: 1.5; }
h1 { font-size: 22px; font-weight: 600; }
h2 { font-size: 17px; font-weight: 600; margin-bottom: 14px; }
h3 { font-size: 14px; font-weight: 600; }

.page { max-width: 1600px; margin: 0 auto; padding: 20px; }
.section { background: #fff; border-radius: 12px; padding: 24px;
           box-shadow: 0 2px 8px rgba(0,0,0,.08); margin-bottom: 24px; }
.page-header { margin-bottom: 20px; }
.page-header p { color: #6b7280; margin-top: 4px; font-size: 13px; }

.cards { display: flex; gap: 14px; margin-bottom: 22px; flex-wrap: wrap; }
.card { flex: 1; min-width: 180px; border-radius: 10px; padding: 18px 20px; }
.card-label { font-size: 11px; font-weight: 600; text-transform: uppercase;
              letter-spacing: .06em; opacity: .7; margin-bottom: 6px; }
.card-value { font-size: 30px; font-weight: 700; line-height: 1; }
.card-desc  { font-size: 11px; margin-top: 6px; opacity: .65; }
.card-hard     { background: #fef2f2; color: #991b1b; border: 1.5px solid #fca5a5; }
.card-soft     { background: #fffbeb; color: #92400e; border: 1.5px solid #fcd34d; }
.card-feasible   { background: #f0fdf4; color: #166534; border: 1.5px solid #86efac; }
.card-infeasible { background: #fef2f2; color: #991b1b; border: 1.5px solid #fca5a5; }
.card-slot     { background: #eff6ff; color: #1e40af; border: 1.5px solid #93c5fd; }

.summary-table { width: 100%; border-collapse: collapse; margin-bottom: 18px; font-size: 13px; }
.summary-table th { background: #f9fafb; padding: 10px 14px; text-align: left;
                    font-weight: 600; font-size: 12px; border-bottom: 2px solid #e5e7eb; }
.summary-table td { padding: 9px 14px; border-bottom: 1px solid #f3f4f6; }
.summary-table tr:last-child td { border-bottom: none; }
.count { font-weight: 700; font-size: 15px; text-align: right; white-space: nowrap; }
.count-zero    { color: #16a34a; }
.count-nonzero { color: #dc2626; }
.count-soft    { color: #d97706; }

.badge { display: inline-block; padding: 2px 8px; border-radius: 4px;
         font-size: 11px; font-weight: 600; }
.badge-hard   { background: #fef2f2; color: #dc2626; border: 1px solid #fca5a5; }
.badge-soft   { background: #fffbeb; color: #d97706; border: 1px solid #fde68a; }
.badge-conflict { background: #dc2626; color: #fff; font-size: 10px;
                  padding: 1px 5px; border-radius: 3px; margin-bottom: 3px;
                  display: block; width: fit-content; }

details { margin-top: 16px; }
summary { cursor: pointer; user-select: none; padding: 10px 16px;
          background: #f9fafb; border: 1px solid #e5e7eb; border-radius: 8px;
          font-weight: 600; font-size: 13px; display: flex; align-items: center; gap: 8px; }
summary::-webkit-details-marker { display: none; }
summary::before { content: "\\25B6"; font-size: 10px; transition: transform .2s; }
details[open] summary::before { transform: rotate(90deg); }
details[open] summary { border-radius: 8px 8px 0 0; border-bottom: none; }
.details-body { border: 1px solid #e5e7eb; border-top: none;
                border-radius: 0 0 8px 8px; overflow-x: auto; }
.filter-bar { padding: 10px 14px; background: #f9fafb;
              display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
.filter-bar input, .filter-bar select {
  padding: 6px 10px; border: 1px solid #d1d5db; border-radius: 6px; font-size: 12px; }
.filter-bar input { flex: 1; min-width: 180px; }
.filter-bar input:focus, .filter-bar select:focus { outline: 2px solid #3b82f6; border-color: #3b82f6; }

.detail-table { width: 100%; border-collapse: collapse; font-size: 12px; }
.detail-table th { background: #1e3a5f; color: #fff; padding: 9px 12px; text-align: left;
                   font-weight: 600; font-size: 11px; white-space: nowrap; }
.detail-table td { padding: 8px 12px; border-bottom: 1px solid #f3f4f6; vertical-align: top; }
.viol-row-hard td { background: #fff5f5; }
.viol-row-soft td { background: #fffdf0; }
.detail-table tr:hover td { background: #e0f2fe !important; }
.no-viol { color: #16a34a; font-weight: 600; padding: 16px; }

.day-tabs { display: flex; gap: 6px; margin-bottom: 16px; flex-wrap: wrap; }
.day-tab { padding: 8px 18px; border-radius: 8px; border: 1px solid #e5e7eb;
           cursor: pointer; font-weight: 600; font-size: 13px; background: #f9fafb;
           color: #374151; transition: background .15s, color .15s; }
.day-tab:hover  { background: #e5e7eb; }
.day-tab.active { background: #1d4ed8; color: #fff; border-color: #1d4ed8; }
.day-panel { display: none; }
.day-panel.active { display: block; }
.day-title { margin-bottom: 12px; color: #374151; font-size: 15px; }

/* ---- Timeline jadwal ---- */
.day-head { display: flex; align-items: baseline; gap: 14px; flex-wrap: wrap;
            border-bottom: 2px solid #0f766e; padding-bottom: 8px; margin-bottom: 12px; }
.day-head h3 { font-size: 18px; color: #0f172a; }
.day-chips { display: flex; gap: 6px; flex-wrap: wrap; }
.chip { font-size: 11px; font-weight: 600; padding: 2px 9px; border-radius: 999px;
        background: #e0f2fe; color: #075985; }
.chip-red { background: #fee2e2; color: #b91c1c; }
.chip-amber { background: #fef3c7; color: #92400e; }
.chip-gray { background: #f1f5f9; color: #475569; }
.tab-dot { display: inline-block; width: 7px; height: 7px; border-radius: 50%;
           background: #dc2626; margin-right: 6px; vertical-align: middle; }
.tab-n { font-size: 10px; margin-left: 6px; opacity: .7; font-weight: 500; }

.tl-scroll { overflow: auto; max-height: 78vh; border: 1px solid #cbd5e1; border-radius: 8px; }
.tl { --lw: 92px; position: relative; }
.tl-head { display: flex; position: sticky; top: 0; z-index: 6; background: #0f172a; }
.tl-corner { width: var(--lw); flex-shrink: 0; position: sticky; left: 0; z-index: 7;
             background: #0f172a; color: #fff; font-weight: 600; font-size: 12px;
             display: flex; align-items: center; padding: 0 10px; border-right: 2px solid #334155; }
.tl-axis { position: relative; flex: 1; height: 44px; }
.ax-slot { position: absolute; top: 0; bottom: 0; border-left: 1px solid #334155; color: #e2e8f0;
           display: flex; flex-direction: column; align-items: center; justify-content: center;
           font-size: 10px; line-height: 1.25; }
.ax-slot b { font-size: 11px; color: #5eead4; }
.ax-break { background: repeating-linear-gradient(135deg,#78350f 0 6px,#92400e 6px 12px); }
.ax-break b { color: #fde68a; }

.tl-body { position: relative; }
.tl-guides { position: absolute; top: 0; bottom: 0; left: var(--lw); right: 0; pointer-events: none; }
.gd-line { position: absolute; top: 0; bottom: 0; border-left: 1px dashed #e2e8f0; }
.gd-break { position: absolute; top: 0; bottom: 0;
            background: repeating-linear-gradient(135deg,#fff7ed 0 8px,#ffedd5 8px 16px); }
.gd-limit { position: absolute; top: 0; bottom: 0; border-left: 2px solid #f87171; opacity: .55; }

.tl-group { position: relative; z-index: 2; background: #f1f5f9; color: #334155; font-weight: 700;
            font-size: 11px; letter-spacing: .04em; text-transform: uppercase; padding: 4px 10px;
            border-top: 1px solid #cbd5e1; border-bottom: 1px solid #cbd5e1; }
.tl-group span { position: sticky; left: 10px; }
.tl-row { display: flex; border-bottom: 1px solid #e2e8f0; }
.tl-room { width: var(--lw); flex-shrink: 0; position: sticky; left: 0; z-index: 4; background: #fff;
           border-right: 2px solid #cbd5e1; font-weight: 700; font-size: 12px; color: #0f172a;
           padding: 8px 10px; display: flex; flex-direction: column; gap: 3px; }
.lab-tag { font-size: 9px; font-weight: 700; color: #fff; background: #0f766e; border-radius: 3px;
           padding: 0 5px; width: fit-content; }
.tl-track { position: relative; flex: 1; }

.blk { position: absolute; height: 78px; padding: 3px 5px 3px 7px; border-radius: 6px;
       background: #fff; border: 1px solid #cbd5e1; border-left: 4px solid var(--pc);
       overflow: hidden; font-size: 10px; line-height: 1.25; z-index: 3; cursor: default;
       box-shadow: 0 1px 2px rgba(15,23,42,.08); transition: opacity .15s, box-shadow .15s; }
.blk:hover { z-index: 5; box-shadow: 0 4px 12px rgba(15,23,42,.22); overflow: visible;
             min-width: 170px; height: auto; min-height: 78px; }
.blk.jn-practicum { background: #f0fdfa; }
.blk-hard { background: #fef2f2 !important; border-color: #fca5a5; border-left-color: #dc2626; }
.blk-soft { border-style: dashed; border-left-style: solid; }
.blk.dim { opacity: .15; }
.blk-top { display: flex; justify-content: space-between; gap: 4px; color: #64748b; font-size: 9px; }
.blk-jenis { font-weight: 700; text-transform: uppercase; color: var(--pc); }
.jn-practicum .blk-jenis { color: #0f766e; }
.blk-warn { color: #b91c1c; font-weight: 800; font-size: 9px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.blk:hover .blk-warn { white-space: normal; }
.blk-note { color: #b45309; font-size: 9px; font-style: italic; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.blk-kode { font-weight: 700; color: #0f172a; font-size: 11px; }
.blk-nama { color: #334155; display: -webkit-box; -webkit-line-clamp: 1; -webkit-box-orient: vertical;
            overflow: hidden; }
.blk:hover .blk-nama { -webkit-line-clamp: unset; }
.blk-foot { display: flex; justify-content: space-between; gap: 4px; margin-top: 2px; color: #475569; }
.blk-prodi { background: var(--pc); color: #fff; font-weight: 700; border-radius: 3px; padding: 0 4px; }

.legend { display: flex; gap: 16px; margin-bottom: 14px; flex-wrap: wrap; align-items: center; }
.legend-item { display: flex; align-items: center; gap: 6px; font-size: 12px; }
.legend-box { width: 14px; height: 14px; border-radius: 3px; flex-shrink: 0; }
.search-row { display: flex; gap: 10px; margin-bottom: 12px; align-items: center; flex-wrap: wrap; }
.search-row select { padding: 7px 10px; border: 1px solid #d1d5db; border-radius: 8px; font-size: 12px; }
.search-row input[type=text] { padding: 7px 12px; border: 1px solid #d1d5db; border-radius: 8px;
                    font-size: 12px; width: 220px; }
.search-row label { font-size: 12px; color: #6b7280; display: flex; align-items: center; gap: 4px; }
"""

JS = """
function showDay(day) {
  document.querySelectorAll('.day-panel').forEach(p => p.classList.remove('active'));
  document.querySelectorAll('.day-tab').forEach(t => t.classList.remove('active'));
  document.getElementById('panel-' + day).classList.add('active');
  document.getElementById('tab-' + day).classList.add('active');
  applyRoomFilter();
}

function filterTable() {
  const q    = document.getElementById('filter-input').value.toLowerCase();
  const tipe = document.getElementById('filter-tipe').value.toLowerCase();
  const pv   = document.getElementById('filter-pv').value.toLowerCase();
  document.querySelectorAll('#detail-table tbody tr').forEach(r => {
    const txt    = r.innerText.toLowerCase();
    const tipeTd = (r.cells[9] || {innerText: ''}).innerText.toLowerCase();
    const pelTd  = (r.cells[7] || {innerText: ''}).innerText.toLowerCase();
    r.style.display = (
      (!q || txt.includes(q)) &&
      (!tipe || tipeTd.includes(tipe)) &&
      (!pv   || pelTd.includes(pv))
    ) ? '' : 'none';
  });
}

function applyRoomFilter() {
  const q     = (document.getElementById('room-search').value || '').toLowerCase();
  const hideE = document.getElementById('hide-empty').checked;
  const onlyC = document.getElementById('only-conflict').checked;
  const prodi = document.getElementById('prodi-filter').value;
  const panel = document.querySelector('.day-panel.active');
  if (!panel) return;
  panel.querySelectorAll('.tl-row').forEach(r => {
    const show = (!q || r.dataset.room.toLowerCase().includes(q)) &&
                 (!hideE || r.dataset.n !== '0') &&
                 (!onlyC || r.dataset.conf === '1');
    r.style.display = show ? '' : 'none';
  });
  panel.querySelectorAll('.tl-group').forEach(g => {
    let el = g.nextElementSibling, any = false;
    while (el && el.classList.contains('tl-row')) {
      if (el.style.display !== 'none') { any = true; break; }
      el = el.nextElementSibling;
    }
    g.style.display = any ? '' : 'none';
  });
  panel.querySelectorAll('.blk').forEach(b =>
    b.classList.toggle('dim', !!prodi && b.dataset.prodi !== prodi));
}
"""

# ═══════════════════════════════════════════════════════
# 8. STATUS & ASSEMBLE HTML
# ═══════════════════════════════════════════════════════
status_class = 'feasible'    if IS_FEASIBLE else 'infeasible'
status_label = 'FEASIBLE &#10003;' if IS_FEASIBLE else 'NOT FEASIBLE &#10007;'
status_desc  = ('Semua hard constraint terpenuhi' if IS_FEASIBLE
                else '%d pelanggaran hard constraint' % HEAVY_TOTAL)

HTML_PARTS = []
HTML_PARTS.append('<!DOCTYPE html>')
HTML_PARTS.append('<html lang="id">')
HTML_PARTS.append('<head>')
HTML_PARTS.append('<meta charset="UTF-8">')
HTML_PARTS.append('<meta name="viewport" content="width=device-width, initial-scale=1.0">')
HTML_PARTS.append('<title>Visualisasi Jadwal Kuliah</title>')
HTML_PARTS.append('<style>%s</style>' % CSS)
HTML_PARTS.append('</head>')
HTML_PARTS.append('<body>')
HTML_PARTS.append('<div class="page">')

HTML_PARTS.append('<div class="page-header">')
HTML_PARTS.append('<h1>&#128197; Visualisasi Jadwal Kuliah</h1>')
HTML_PARTS.append('<p>Hasil optimasi Coati Optimization Algorithm (COA) &mdash; %d sesi dijadwalkan dari %d mata kuliah</p>' % (len(df), df['Kode_MK'].nunique()))
HTML_PARTS.append('</div>')

HTML_PARTS.append('<div class="section">')
HTML_PARTS.append('<h2>&#128269; Bagian 1 &mdash; Analisis Pelanggaran Constraint</h2>')

HTML_PARTS.append('<div class="cards">')
HTML_PARTS.append(
    '<div class="card card-hard">'
    '<div class="card-label">Hard Penalty</div>'
    '<div class="card-value">%d</div>'
    '<div class="card-desc">Total nilai penalti hard constraint</div>'
    '</div>' % HEAVY_TOTAL
)
HTML_PARTS.append(
    '<div class="card card-soft">'
    '<div class="card-label">Soft Penalty</div>'
    '<div class="card-value">%d</div>'
    '<div class="card-desc">Total nilai penalti soft constraint</div>'
    '</div>' % LIGHT_TOTAL
)
HTML_PARTS.append(
    '<div class="card card-slot">'
    '<div class="card-label">Total Slot Dijadwalkan</div>'
    '<div class="card-value">%d</div>'
    '<div class="card-desc">%d MK &middot; %d sesi unik (hari, jam, menit, ruang)</div>'
    '</div>' % (len(df), df["Kode_MK"].nunique(),
                df.groupby(["Hari","Jam","Menit","Ruang"]).ngroups)
)
HTML_PARTS.append(
    '<div class="card card-%s">'
    '<div class="card-label">Status Jadwal</div>'
    '<div class="card-value" style="font-size:18px">%s</div>'
    '<div class="card-desc">%s</div>'
    '</div>' % (status_class, status_label, status_desc)
)
HTML_PARTS.append('</div>')

HTML_PARTS.append('<h3 style="margin-bottom:10px">Jumlah Pelanggaran per Jenis Constraint</h3>')
HTML_PARTS.append(render_summary_table())

HTML_PARTS.append('<details>')
HTML_PARTS.append(
    '<summary>&#128196; Details &mdash; Mata Kuliah Bermasalah'
    '&nbsp;<span class="badge badge-hard">%d hard</span>'
    '&nbsp;<span class="badge badge-soft">%d soft</span>'
    '</summary>' % (hard_detected, soft_detected)
)
HTML_PARTS.append('<div class="details-body">')
HTML_PARTS.append(
    '<div class="filter-bar">'
    '<input type="text" id="filter-input" placeholder="Cari kode MK, nama MK, dosen..." oninput="filterTable()">'
    '<select id="filter-tipe" onchange="filterTable()">'
    '<option value="">Semua Tipe</option>'
    '<option value="Hard">Hard</option>'
    '<option value="Soft">Soft</option>'
    '</select>'
    '<select id="filter-pv" onchange="filterTable()">'
    '<option value="">Semua Pelanggaran</option>'
    '<option value="Ruang_Bentrok">Ruang_Bentrok</option>'
    '<option value="Dosen_Bentrok">Dosen_Bentrok</option>'
    '<option value="Diluar_Waktu">Diluar_Waktu</option>'
    '<option value="Lecture_Pakai_Lab">Lecture_Pakai_Lab</option>'
    '<option value="Praktikum_Tanpa_Lab">Praktikum_Tanpa_Lab</option>'
    '<option value="Dosen_SKS_Diluar_Range">Dosen_SKS_Diluar_Range</option>'
    '<option value="Prioritas_MK">Prioritas_MK</option>'
    '<option value="Perpindahan_Gedung_Lantai">Perpindahan_Gedung_Lantai</option>'
    '</select>'
    '</div>'
)
HTML_PARTS.append(render_detail_table())
HTML_PARTS.append('</div>')
HTML_PARTS.append('</details>')
HTML_PARTS.append('</div>')

HTML_PARTS.append('<div class="section">')
HTML_PARTS.append('<h2>&#128203; Bagian 2 &mdash; Jadwal Perkuliahan per Hari</h2>')

legend_items = [
    ('background:#fff;border:1px solid #cbd5e1;border-left:4px solid #64748b', 'Teori, tanpa pelanggaran'),
    ('background:#f0fdfa;border:1px solid #cbd5e1;border-left:4px solid #0f766e', 'Praktikum'),
    ('background:#fef2f2;border:1px solid #fca5a5;border-left:4px solid #dc2626', 'Pelanggaran hard'),
    ('background:#fff;border:1px dashed #cbd5e1;border-left:4px solid #64748b', 'Pelanggaran soft'),
    ('background:repeating-linear-gradient(135deg,#fff7ed 0 4px,#ffedd5 4px 8px)', 'Istirahat'),
]
HTML_PARTS.append('<div class="legend">')
for sty, lbl in legend_items:
    HTML_PARTS.append('<div class="legend-item"><div class="legend-box" style="%s"></div>'
                      '<span>%s</span></div>' % (sty, lbl))
for p in prodi_list:
    HTML_PARTS.append('<div class="legend-item"><span class="blk-prodi" style="--pc:%s;font-size:10px">%s</span>'
                      '<span>%s</span></div>' % (PRODI_COLOR[p], e(prodi_abbr(p)), e(p)))
HTML_PARTS.append('</div>')

HTML_PARTS.append(
    '<div class="search-row">'
    '<input type="text" id="room-search" placeholder="&#128269; Cari ruangan (mis: F2.5)" oninput="applyRoomFilter()">'
    '<select id="prodi-filter" onchange="applyRoomFilter()"><option value="">Semua prodi</option>%s</select>'
    '<label><input type="checkbox" id="hide-empty" onchange="applyRoomFilter()"> Sembunyikan ruangan kosong</label>'
    '<label><input type="checkbox" id="only-conflict" onchange="applyRoomFilter()"> Hanya ruangan berkonflik</label>'
    '</div>' % ''.join('<option value="%s">%s</option>' % (e(p), e(p)) for p in prodi_list)
)

HTML_PARTS.append('<div class="day-tabs">%s</div>' % render_day_tabs())
HTML_PARTS.append(render_day_panels())

HTML_PARTS.append('</div>')
HTML_PARTS.append('</div>')
HTML_PARTS.append('<script>%s</script>' % JS)
HTML_PARTS.append('</body>')
HTML_PARTS.append('</html>')

html_content = '\n'.join(HTML_PARTS)
with open(HTML_PATH, 'w', encoding='utf-8') as f:
    f.write(html_content)

print("=" * 50)
print("  Visualisasi.html berhasil dibuat!")
print("=" * 50)
print("  Total sesi     : %d" % len(df))
print("  Total MK       : %d" % df['Kode_MK'].nunique())
print("  Hard penalty   : %d" % HEAVY_TOTAL)
print("  Soft penalty   : %d" % LIGHT_TOTAL)
print("  Feasible       : %s" % IS_FEASIBLE)
print("  Hard terdeteksi: %d" % hard_detected)
for k, v in sorted(viol_counts.items()):
    print("    %-25s: %d" % (k, v))
print("=" * 50)