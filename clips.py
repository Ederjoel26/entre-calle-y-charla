#!/usr/bin/env python3
"""Clips verticales de Entre Calle y Charla: fetch | sheet | inspect | render (ver SKILL.md)."""
import array, glob, json, math, os, re, subprocess, sys, tempfile

BASE = os.path.expanduser('~/Videos/entre-calle-y-charla')
FPS, HOLD, W, H = 30, 6, 64, 36  # HOLD: fotogramas sucios a cada lado de un fundido entre camaras
UNKNOWN_CAM = 45  # misma camara < 26, camaras distintas ~70
CAMS = {
    'abierto': {'ref': None, 'mode': 'stack', 'rects': [[720, 640, 40, 240], [720, 640, 1200, 230]]},
    'gorra': {'ref': None, 'mode': 'crop', 'rects': [[600, 1068, 820, 6]]},
    'sombrero': {'ref': None, 'mode': 'crop', 'rects': [[586, 1042, 707, 4]]},
}
BAD = re.compile(r'^(cabr[oó]n(es|a|as)?|cog(í|i|er|es|ió|en)|ching\w*|pinches?|pendej\w*|put[ao]s?|putiza|verga\w*'
                 r'|mam(es|ar|ada|adas|ón)|culos?|culer\w*|huev(os|ote\w*|ón)|cagad?\w*|mierda)$', re.I)
MASKED = re.compile(r'\[\s*_+\s*\]')
SOUND = re.compile(r'^\[(?!\s*_)')
ASS_HEAD = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Sub,Noto Sans Black,100,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,7,2,5,60,60,0,1
Style: Hook,Noto Sans Black,84,&H00000000,&H00000000,&H0000E5FF,&H0000E5FF,0,0,0,0,100,100,0,0,3,14,0,8,90,90,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def run(*cmd):
    r = subprocess.run(cmd, capture_output=True)
    if r.returncode:
        sys.exit(f'ERROR en {cmd[0]}:\n' + r.stderr.decode(errors='replace')[-2500:])
    return r.stdout


def ffmpeg(*args):
    return run('ffmpeg', '-v', 'error', '-y', *args)


def secs(t):
    if isinstance(t, (int, float)):
        return float(t)
    v = 0.0
    for p in t.split(':'):
        v = v * 60 + float(p)
    return v


def clock(t):
    t = int(t)
    return f'{t // 3600}:{t // 60 % 60:02}:{t % 60:02}' if t >= 3600 else f'{t // 60:02}:{t % 60:02}'


def load(path):
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def words(d):
    out = [((e['tStartMs'] + s.get('tOffsetMs', 0)) / 1000, s['utf8'].strip())
           for e in load(d + '/subs.json3')['events'] for s in e.get('segs', []) if s['utf8'].strip()]
    return sorted(out)


def fetch(url):
    m = re.search(r'(?:v=|youtu\.be/|shorts/|live/|embed/)([\w-]{11})', url)
    if not m:
        sys.exit('No reconozco el enlace de YouTube')
    vid, url = m[1], 'https://www.youtube.com/watch?v=' + m[1]
    d = f'{BASE}/{vid}'
    os.makedirs(d, exist_ok=True)
    print(run('yt-dlp', '--skip-download', '--print',
              'TITULO: %(title)s\nCANAL: %(channel)s\nDURACION: %(duration_string)s\nDESCRIPCION: %(description)s', url).decode())
    if not os.path.exists(d + '/video.mp4'):
        run('yt-dlp', '--no-progress', '-f', 'bv*[height<=1080][vcodec^=avc1]+ba[ext=m4a]/b[height<=1080]',
            '--merge-output-format', 'mp4', '-o', d + '/video.%(ext)s', url)
    if not os.path.exists(d + '/subs.json3'):
        run('yt-dlp', '--skip-download', '--write-auto-subs', '--sub-langs', 'es,es-orig', '--sub-format', 'json3',
            '-o', d + '/dl', url)
        got = sorted(glob.glob(d + '/dl.*.json3'))
        if not got:
            sys.exit('El video no tiene subtitulos automaticos en espanol todavia')
        os.replace(got[0], d + '/subs.json3')
        for g in got[1:]:
            os.remove(g)
    if not os.path.exists(d + '/cams.json'):
        with open(d + '/cams.json', 'w', encoding='utf-8') as f:
            json.dump(CAMS, f, indent=1)
    lines, start, cur = [], None, []
    for t, x in words(d):
        if start is not None and t - start > 15:
            lines.append(f'{clock(start)} ' + ' '.join(cur))
            start, cur = None, []
        if start is None:
            start = t
        cur.append(x)
    if cur:
        lines.append(f'{clock(start)} ' + ' '.join(cur))
    with open(d + '/transcript.txt', 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')
    print(f'CARPETA: {d}\nTRANSCRIPCION: {d}/transcript.txt ({len(lines)} lineas)')


def sheet(d, *times):
    dur = float(run('ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', d + '/video.mp4'))
    ts = [secs(t) for t in times] or [dur * (i + .5) / 24 for i in range(24)]
    with tempfile.TemporaryDirectory() as tmp:
        for i, t in enumerate(ts):
            ffmpeg('-ss', f'{t:.3f}', '-i', d + '/video.mp4', '-frames:v', '1', '-vf',
                   f'scale=480:270,drawtext=text={t:.0f}s:fontsize=34:fontcolor=yellow:box=1:boxcolor=black:x=6:y=6',
                   f'{tmp}/{i:03}.png')
        cols = min(4, len(ts))
        ffmpeg('-i', tmp + '/%03d.png', '-vf', f'tile={cols}x{math.ceil(len(ts) / cols)}', '-frames:v', '1', d + '/sheet.png')
    print(d + '/sheet.png')


def grays(d, t, dur):
    b = run('ffmpeg', '-v', 'error', '-ss', f'{t:.4f}', '-t', f'{dur:.4f}', '-i', d + '/video.mp4', '-vf',
            f'fps={FPS},scale={W}:{H},format=gray', '-f', 'rawvideo', '-')
    return [b[i:i + W * H] for i in range(0, len(b) - W * H + 1, W * H)]


def shots(d, a, n):
    """[(camara, primer fotograma relativo)] entre a y a + n fotogramas."""
    cams = {k: c for k, c in load(d + '/cams.json').items() if c['ref'] is not None}
    if not cams:
        sys.exit('Falta "ref" en cams.json: mira sheet.png y pon un segundo de referencia por camara')
    refs = {k: grays(d, secs(c['ref']), .2)[0] for k, c in cams.items()}
    runs = []
    for i, f in enumerate(grays(d, a, n / FPS)):
        dist = {k: sum(abs(p - q) for p, q in zip(f, r)) / len(f) for k, r in refs.items()}
        k = min(dist, key=dist.get)
        if not runs or runs[-1][0] != k:
            runs.append([k, i, []])
        runs[-1][2].append(dist[k])
    out = []
    for k, i, ds in runs:
        if sorted(ds)[len(ds) // 2] > UNKNOWN_CAM:
            sys.exit(f'Camara desconocida hacia {a + i / FPS:.1f}s: anadela a cams.json')
        if out and (len(ds) < 2 * HOLD + 2 or out[-1][0] == k):
            continue  # parpadeo dentro de un fundido
        out.append((k, i))
    return [(out[0][0], 0)] + out[1:]


def inspect(d, a, b):
    a, b = secs(a), secs(b)
    ws = words(d)
    for lab, t in (('INICIO', a), ('FINAL', b)):
        print(lab, ' '.join(f'{x:.2f}:{w}' for x, w in ws if t - 5 < x < t + 5))
        r = subprocess.run(['ffmpeg', '-hide_banner', '-nostats', '-ss', str(max(0, t - 5)), '-t', '10', '-i', d + '/video.mp4',
                            '-vn', '-af', 'silencedetect=n=-32dB:d=0.18', '-f', 'null', '-'], capture_output=True)
        pauses = re.findall(r'silence_(start|end): ([\d.]+)', r.stderr.decode())
        print('  pausas', ' '.join(f'{"[" if k == "start" else ""}{float(v) + max(0, t - 5):.2f}{"]" if k == "end" else ""}' for k, v in pauses))
    print('CAMARAS', [(k, round(a + i / FPS, 2)) for k, i in shots(d, a, round((b - a) * FPS))])


def ass_time(t):
    c = round(max(0, t) * 100)
    return f'{c // 360000}:{c // 6000 % 60:02}:{c // 100 % 60:02}.{c % 100:02}'


def subtitles(clip, ws, dur, sh, cams):
    """Devuelve (texto ASS, intervalos de pitido)."""
    fixes = clip.get('fix', [])
    ws = [[t, x] for t, x in ws]
    for t, new in fixes:
        min(ws, key=lambda w: abs(w[0] - t))[1] = new
    beeps, items = [list(b) for b in clip.get('beep', [])], []
    for i, (t, x) in enumerate(ws):
        nxt = ws[i + 1][0] if i + 1 < len(ws) else dur
        core = re.sub(r'[^\w]|_', '', x)
        masked = bool(MASKED.search(x))
        bad = (masked or BAD.match(core)) and not any(abs(t - s) < .1 for s in clip.get('nobeep', []))
        if bad:
            beeps.append([max(0, t - .08), min(dur, min(nxt, t + .7) + .05)])
        if not x or SOUND.match(x) or core.lower() == 'eh' or (i and ws[i - 1][1] == x):
            continue
        shown = '****' if masked else core[0] + '*' * (len(core) - 1) if bad else x
        items.append((max(0, t), min(nxt, t + .9), re.sub(r'[.,]+$', '', shown), x))
    groups = []
    for it in items:
        g = groups[-1] if groups else None
        if (not g or len(g) == 3 or len(' '.join(q[2] for q in g)) + 1 + len(it[2]) > 18
                or it[0] - g[-1][0] > .95 or g[-1][3][-1] in '.,?!'):
            groups.append([it])
        else:
            g.append(it)
    stacked = cams[sh[0][0]]['mode'] == 'stack'
    pos = r'{\an2\pos(540,850)}' if stacked else r'{\an8\pos(540,210)}'
    ev = [f'Dialogue: 1,0:00:00.00,0:00:03.50,Hook,,0,0,0,,{pos}{clip["hook"]}']
    for gi, g in enumerate(groups):
        gend = min(g[-1][1] + .15, groups[gi + 1][0][0] if gi + 1 < len(groups) else dur)
        for i, (t, *_ ) in enumerate(g):
            end = g[i + 1][0] if i + 1 < len(g) else gend
            if end <= t:
                continue
            cam = [k for k, f in sh if t >= f / FPS - .05][-1]
            y = 960 if cams[cam]['mode'] == 'stack' else 1250
            text = ' '.join(r'{\c&H00E5FF&}' + q[2] + r'{\c&HFFFFFF&}' if j == i else q[2] for j, q in enumerate(g))
            ev.append(f'Dialogue: 0,{ass_time(t)},{ass_time(end)},Sub,,0,0,0,,' + r'{\an5\pos(540,' + f'{y})}}' + text)
    return ASS_HEAD + '\n'.join(ev) + '\n', sorted(beeps)


def video_graph(sh, cams, n):
    """Encuadra cada plano y cambia los fundidos por cortes secos (congela HOLD fotogramas limpios)."""
    c, N = [i for _, i in sh], len(sh)
    g = [f'[0:v]fps={FPS},scale=1920:1080,split={N}' + ''.join(f'[s{i}]' for i in range(N))]
    for i, (k, _) in enumerate(sh):
        h0, h1, end = (HOLD if i else 0), (HOLD if i < N - 1 else 0), (c[i + 1] if i < N - 1 else n)
        t = (f'[s{i}]trim=start_frame={c[i] + h0}:end_frame={end - h1},setpts=PTS-STARTPTS,'
             f'tpad=start={h0}:stop={h1}:start_mode=clone:stop_mode=clone')
        r = [':'.join(map(str, q)) for q in cams[k]['rects']]
        if cams[k]['mode'] == 'stack':
            g += [f'{t},split[l{i}][r{i}]', f'[l{i}]crop={r[0]},scale=1080:960:flags=lanczos[L{i}]',
                  f'[r{i}]crop={r[1]},scale=1080:960:flags=lanczos[R{i}]', f'[L{i}][R{i}]vstack,setsar=1[v{i}]']
        else:
            g.append(f'{t},crop={r[0]},scale=1080:1920:flags=lanczos,setsar=1[v{i}]')
    g.append(''.join(f'[v{i}]' for i in range(N)) + f'concat=n={N}:v=1:a=0[base]')
    return g


def check(path, n):
    v = run('ffprobe', '-v', 'error', '-select_streams', 'v', '-show_entries', 'stream=width,height,nb_frames', '-of', 'csv=p=0', path).decode().strip()
    if v != f'1080,1920,{n}':
        sys.exit(f'{path}: esperaba 1080,1920,{n} y salio {v}')
    err = subprocess.run(['ffmpeg', '-v', 'error', '-i', path, '-f', 'null', '-'], capture_output=True).stderr
    if err:
        sys.exit(f'{path}: errores al decodificar\n{err.decode()[:800]}')


def level(path, a, b):
    s = array.array('h', run('ffmpeg', '-v', 'error', '-ss', f'{a:.3f}', '-t', f'{b - a:.3f}', '-i', path, '-ac', '1', '-ar', '8000', '-f', 's16le', '-'))
    return 20 * math.log10(max(1, math.sqrt(sum(x * x for x in s) / max(1, len(s)))) / 32768)


def render(d, plan, *only):
    cams, ws = load(d + '/cams.json'), words(d)
    for sub in ('clips', 'clips-final', 'review'):
        os.makedirs(f'{d}/{sub}', exist_ok=True)
    for clip in load(plan):
        name = clip['name']
        if not re.fullmatch(r'[\w-]+', name):
            sys.exit(f'Nombre no valido: {name}')
        if only and name not in only:
            continue
        fa = round(secs(clip['start']) * FPS)
        a, n = fa / FPS, round(secs(clip['end']) * FPS) - fa
        dur = n / FPS
        sh = shots(d, a, n)
        for _, i in sh[1:]:
            if i < 2 * HOLD or n - i < 2 * HOLD:
                sys.exit(f'{name}: cambio de camara pegado al borde ({a + i / FPS:.2f}s); mueve el inicio o el final')
        near = [(round(t - a, 2), x) for t, x in ws if a - .05 <= t < a + dur - .05]
        ass, beeps = subtitles(clip, near, dur, sh, cams)
        ass_path = f'{d}/review/{name}.ass'
        with open(ass_path, 'w', encoding='utf-8') as f:
            f.write(ass)
        on = '+'.join(f'between(t,{x:.2f},{y:.2f})' for x, y in beeps) or '0'
        fade = f'afade=t=in:d=0.03,afade=t=out:st={dur - .08:.3f}:d=0.08'
        graph = video_graph(sh, cams, n) + [
            f'[base]split[clean][b2]', f'[b2]ass={ass_path}[final]',
            f'[0:a]atrim=0:{dur},{fade},aformat=channel_layouts=stereo,asplit[ac][a2]',
            f"[a2]volume=0:enable='{on}'[sp]",
            f"sine=f=1000:r=44100:d={dur},volume=1.1,volume=0:enable='not({on})',aformat=channel_layouts=stereo[bp]",
            '[sp][bp]amix=inputs=2:normalize=0:duration=first[af]']
        enc = ['-c:v', 'libx264', '-crf', '18', '-preset', 'medium', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '192k', '-movflags', '+faststart']
        out, fin = f'{d}/clips/{name}.mp4', f'{d}/clips-final/{name}.mp4'
        ffmpeg('-ss', f'{a:.4f}', '-t', f'{dur + .5:.3f}', '-i', d + '/video.mp4', '-filter_complex', ';'.join(graph),
               '-map', '[clean]', '-map', '[ac]', *enc, out, '-map', '[final]', '-map', '[af]', *enc, fin)
        check(out, n)
        check(fin, n)
        for x, y in beeps:
            if y - x > .15 and not -27 < level(fin, x + .05, y - .05) < -19:
                sys.exit(f'{name}: el pitido de {x:.2f}s no suena como deberia')
        pick = sorted({45, n // 2, n - 1} | {f for _, i in sh[1:] for f in (i - 1, i)} | {round((x + y) / 2 * FPS) for x, y in beeps})
        sel = '+'.join(f'eq(n,{p})' for p in pick)
        ffmpeg('-i', fin, '-vf', f"select='{sel}',scale=200:-2,tile={min(8, len(pick))}x{math.ceil(len(pick) / 8)}",
               '-frames:v', '1', '-fps_mode', 'vfr', f'{d}/review/{name}.png')
        print(f'{name}: {clock(a)} - {clock(a + dur)} ({dur:.1f}s) camaras={[k for k, _ in sh]} pitidos={[clock(x) for x, _ in beeps]}')
        print('  texto:', ' '.join(f'{t:.1f}:{x}' for t, x in near))


if __name__ == '__main__':
    cmds = {'fetch': fetch, 'sheet': sheet, 'inspect': inspect, 'render': render}
    if len(sys.argv) < 3 or sys.argv[1] not in cmds:
        sys.exit('uso: clips.py fetch URL | sheet DIR [t...] | inspect DIR INICIO FIN | render DIR plan.json [nombre...]')
    cmds[sys.argv[1]](*sys.argv[2:])
