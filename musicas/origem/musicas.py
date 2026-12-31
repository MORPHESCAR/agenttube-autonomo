# Composição própria: harmonia, melodia e forma escritas para o canal Mentes Inspiradoras (31/12/2026).
def m(txt, inicio=0):
    """'2:D4 1:E4 1:-': duração em tempos e nota ('-' é pausa)."""
    t, r = inicio, []
    for x in txt.replace('|', ' ').split():
        d, n = x.split(':'); d = float(d)
        if n != '-': r.append((t, d, n))
        t += d
    return r
MUSICAS = {
 # Ré maior, 4/4, piano à frente
 'aguas-de-paz': dict(semente=11, bpm=62, compasso=4, feltro=2600, brilho=.15,
  arpejo=[[(0,0),(1,2),(1.5,3),(2.5,4),(3,3)],[(0,0),(1,1),(1.5,3),(2,4),(3,2)],[(0,0),(.5,1),(1.5,3),(2.5,2),(3.5,4)]],
  partes={
   'A': dict(acordes=['D2 A3 D4 F#4 A4','C#2 A3 C#4 E4 A4','B1 F#3 D4 E4 A4','G2 D3 B3 D4 A4','F#2 A3 D4 F#4 A4','E2 G3 B3 D4 F#4','A1 A3 D4 E4 A4','A1 A3 C#4 E4 A4'],
    melodia=[m('1:- 1.5:A4 .5:F#4 1:E4 | 2.5:C#5 .5:B4 1:A4 | 1:- 1.5:D5 .5:C#5 1:A4 | 3:B4 1:- | 1:- 1.5:F#4 .5:A4 1:D5 | 2:B4 1:G4 1:F#4 | 3:E4 1:- | 1:- 1:C#4 2:E4'),
             m('1:- 1:F#5 1:E5 1:D5 | 3:E5 1:C#5 | 1:- 1:D5 1:F#5 1:E5 | 2.5:D5 .5:B4 1:A4 | 1:- 1.5:A4 .5:D5 1:F#5 | 2:G5 2:E5 | 3:D5 1:- | 1:- 1:E5 2:C#5')]),
   'B': dict(acordes=['G2 D3 B3 D4 G4','A2 E3 C#4 E4 A4','B2 F#3 B3 D4 F#4','F#2 E3 A3 C#4 F#4','G2 D3 B3 D4 A4','F#2 D3 A3 D4 F#4','E2 G3 B3 D4 G4','A1 A3 D4 E4 G4'],
    melodia=[m('2:B4 1:D5 1:G5 | 2.5:E5 .5:D5 1:C#5 | 2:D5 1:F#5 1:B5 | 3:A5 1:- | 1:- 1:B4 1:D5 1:A5 | 2:F#5 1:E5 1:D5 | 2.5:B4 .5:D5 1:G5 | 2:E5 2:D5')]),
   'I': dict(acordes=['D2 A3 D4 E4 A4','G2 D3 B3 D4 A4','D2 A3 D4 F#4 A4','G2 D3 B3 D4 A4'], melodia=[m('16:-')]),
  },
  forma=[('I',dict(pad=1,arpejo=.55)),('A',dict(pad=1,arpejo=.6,melodia=.7)),('A',dict(pad=1,arpejo=.6,melodia=.65,var=1,cordas=.35)),
         ('B',dict(pad=1,arpejo=.65,melodia=.7,cordas=.6,baixo=.35)),('I',dict(pad=1.1,arpejo=.5,cordas=.4)),
         ('A',dict(pad=1,arpejo=.6,melodia=.75,cordas=.55,baixo=.35,harpa=.25)),('B',dict(pad=1,arpejo=.7,melodia=.75,cordas=.8,baixo=.45,dobra=1)),
         ('A',dict(pad=1.1,arpejo=.55,melodia=.6,var=1,cordas=.6,baixo=.3)),('I',dict(pad=1.2,cordas=.45,harpa=.3)),
         ('A',dict(pad=1,arpejo=.5,melodia=.6,oitava=0)),('B',dict(pad=1,arpejo=.6,melodia=.65,cordas=.6,baixo=.35)),('A',dict(pad=1,arpejo=.55,melodia=.6,cordas=.4)),('I',dict(pad=1,arpejo=.45))],
  fim='D2 A3 D4 F#4 A4', mesa=dict(piano=1.5,cordas=.24,pad=1.5,harpa=1.6,baixo=.6), sala=dict(piano=.55,cordas=.20,pad=.5,harpa=1.2,baixo=.05)),
 # Sol maior, 3/4, mais luminosa, com harpa
 'luz-da-manha': dict(semente=23, bpm=80, compasso=3, feltro=3000, brilho=.25,
  arpejo=[[(0,0),(1,2),(1.5,3),(2,4),(2.5,3)],[(0,1),(.5,2),(1,3),(2,4),(2.5,2)]],
  partes={
   'A': dict(acordes=[a for x in ['G2 D3 B3 D4 G4','F#2 D3 A3 D4 G4','E2 B3 D4 E4 G4','C2 G3 C4 D4 G4','B1 G3 B3 D4 G4','A1 G3 C4 E4 G4','C2 G3 C4 E4 A4','D2 A3 C4 D4 G4'] for a in (x,x)],
    melodia=[m('1:- 1:D5 1:B4 | 3:A4 | 1:- 1:B4 1:D5 | 3:F#4 | 1:- 1:G4 1:B4 | 2:E5 1:D5 | 3:C5 | 2:B4 1:G4 | 1:- 1:D5 1:G5 | 3:F#5 | 1:- 1:E5 1:C5 | 3:B4 | 1:- 1:A4 1:C5 | 2:E5 1:D5 | 3:A4 | 3:-')]),
   'B': dict(acordes=[a for x in ['E2 B3 D4 G4 B4','C2 G3 C4 E4 G4','G2 D3 B3 D4 G4','D2 A3 D4 F#4 A4','E2 B3 D4 G4 B4','C2 G3 C4 E4 A4','A1 G3 C4 E4 G4','D2 A3 C4 D4 G4'] for a in (x,x)],
    melodia=[m('2:G5 1:F#5 | 3:E5 | 1:- 1:D5 1:E5 | 3:G5 | 2:B5 1:A5 | 3:G5 | 1:- 1:F#5 1:E5 | 3:D5 | 2:G5 1:A5 | 3:B5 | 1:- 1:A5 1:G5 | 3:E5 | 1:- 1:C5 1:E5 | 2:G5 1:E5 | 3:D5 | 3:-')]),
   'I': dict(acordes=['G2 D3 B3 D4 A4']*2+['C2 G3 C4 D4 G4']*2+['G2 D3 B3 D4 A4']*2+['C2 G3 C4 E4 G4']*2, melodia=[m('24:-')]),
  },
  forma=[('I',dict(pad=1,harpa=.4)),('A',dict(pad=1,arpejo=.55,melodia=.65)),('A',dict(pad=1,arpejo=.55,melodia=.65,cordas=.4,harpa=.25)),('B',dict(pad=1,arpejo=.6,melodia=.65,cordas=.65,baixo=.35)),
         ('I',dict(pad=1.1,harpa=.4,cordas=.35)),('A',dict(pad=1,arpejo=.55,melodia=.7,cordas=.55,baixo=.3)),('B',dict(pad=1,arpejo=.6,melodia=.7,cordas=.8,baixo=.4,dobra=1)),('B',dict(pad=1,arpejo=.55,melodia=.55,cordas=.6,baixo=.35,oitava=-1)),
         ('I',dict(pad=1.2,cordas=.4)),('A',dict(pad=1,arpejo=.5,melodia=.6,harpa=.25)),('B',dict(pad=1,arpejo=.55,melodia=.6,cordas=.55,baixo=.3)),('A',dict(pad=1,arpejo=.5,melodia=.55,cordas=.4)),('I',dict(pad=1,harpa=.35))],
  fim='G2 D3 B3 D4 G4', mesa=dict(piano=1.5,cordas=.22,pad=1.5,harpa=1.0,baixo=.6), sala=dict(piano=.55,cordas=.18,pad=.5,harpa=.8,baixo=.05)),
 # Fá maior, 4/4 bem lento, contemplativa, violoncelos cantando
 'quietude': dict(semente=37, bpm=54, compasso=4, feltro=2200, brilho=.05,
  arpejo=[[(0,0),(1,2),(2,3),(3,4)],[(0,0),(1.5,3),(2.5,2)]],
  partes={
   'A': dict(acordes=['F2 C3 A3 C4 E4','D2 C3 A3 D4 F4','Bb1 F3 Bb3 C4 D4','C2 G3 C4 D4 F4','A1 F3 A3 C4 F4','G1 F3 Bb3 D4 F4','Bb1 F3 Bb3 D4 F4','C2 G3 C4 E4 G4'],
    melodia=[m('1:- 2:C4 1:A3 | 3:F4 1:E4 | 1:- 2:D4 1:C4 | 3:G3 1:- | 1:- 2:A3 1:C4 | 2:D4 2:F4 | 3:D4 1:Bb3 | 3:C4 1:-'),
             m('4:- | 1:- 1:A4 2:F4 | 4:- | 1:- 1:G4 2:D4 | 4:- | 1:- 1:Bb4 2:F4 | 4:- | 1:- 1:G4 2:E4')]),
   'B': dict(acordes=['Bb1 F3 D4 F4 A4','C2 G3 C4 E4 G4','D2 A3 D4 F4 A4','A1 E3 A3 C4 G4','Bb1 F3 D4 F4 A4','F2 C3 A3 C4 F4','G1 D3 Bb3 D4 F4','C2 G3 C4 F4 G4'],
    melodia=[m('2:F4 1:D4 1:F4 | 3:G4 1:E4 | 2:F4 1:A4 1:G4 | 3:E4 1:C4 | 2:D4 1:F4 1:A4 | 3:C5 1:A4 | 2:Bb4 1:A4 1:F4 | 3:G4 1:-')]),
   'I': dict(acordes=['F2 C3 A3 C4 G4','Bb1 F3 Bb3 D4 A4','F2 C3 A3 C4 F4','Bb1 F3 Bb3 C4 F4'], melodia=[m('16:-')]),
  },
  forma=[('I',dict(pad=1.1)),('A',dict(pad=1.1,arpejo=.5,melodia=.55,var=1)),('A',dict(pad=1,arpejo=.45,melodia=.8,voz='cello',cordas=.25)),('B',dict(pad=1,arpejo=.5,melodia=.6,cordas=.6,baixo=.3)),
         ('I',dict(pad=1.2,harpa=.3)),('A',dict(pad=1,arpejo=.45,melodia=.85,voz='cello',cordas=.35,baixo=.25)),('B',dict(pad=1,arpejo=.55,melodia=.6,cordas=.75,baixo=.35)),('A',dict(pad=1.1,arpejo=.45,melodia=.5,var=1,cordas=.4)),
         ('I',dict(pad=1.2,cordas=.3)),('A',dict(pad=1,arpejo=.45,melodia=.75,voz='cello')),('I',dict(pad=1.1,arpejo=.4))],
  fim='F2 C3 A3 C4 F4', mesa=dict(piano=1.9,cordas=.32,pad=1.7,harpa=1.8,baixo=.7), sala=dict(piano=.7,cordas=.24,pad=.55,harpa=1.4,baixo=.05)),
}
for n, M in MUSICAS.items():                                     # confere se cada melodia cabe na sua parte
    for k, S in M['partes'].items():
        for mel in S['melodia']: assert all(p + d <= len(S['acordes']) * M['compasso'] + 1e-6 for p, d, _ in mel), (n, k)
