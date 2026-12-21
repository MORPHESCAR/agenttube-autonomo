"""Gera amostras de narração do blog para escolher a voz de ouvido (não publica nada).

Pega o começo de um estudo, limpa o texto e narra com a voz Antonio (edge-tts)
em algumas combinações de velocidade e tom. Os arquivos vão para a pasta saida_narracao/.
"""
import asyncio
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import edge_tts
import leitura_biblica

ARQUIVO = os.environ.get('ESTUDO', 'blog/estudos/01-001-genesis-1.md')
LIMITE = int(os.environ.get('LIMITE', '1800'))   # caracteres da amostra (cerca de 2 minutos)

VARIACOES = [
    ('a_normal',     'pt-BR-AntonioNeural', '+0%',  '+0Hz'),
    ('b_lenta',      'pt-BR-AntonioNeural', '-10%', '-3Hz'),
    ('c_lenta_grave', 'pt-BR-AntonioNeural', '-14%', '-6Hz'),
    ('d_bem_grave',  'pt-BR-AntonioNeural', '-18%', '-10Hz'),
]


def texto_para_voz(caminho):
    bruto = open(caminho, encoding='utf-8').read()
    # os arquivos têm o cabeçalho (titulo:, slug:...) terminado por uma linha '---'
    corpo = bruto.split('\n---\n', 1)[1] if '\n---\n' in bruto else bruto
    corpo = re.sub(r'^Texto base:\s*', 'Texto base: ', corpo.strip(), flags=re.M)
    corpo = re.sub(r'[*_#>`]+', '', corpo)
    corpo = re.sub(r'\[([^\]]+)\]\([^)]*\)', r'\1', corpo)
    corpo = re.sub(r'\n{2,}', '\n\n', corpo).strip()
    corpo = leitura_biblica.para_a_voz(corpo)
    if len(corpo) > LIMITE:
        corte = corpo.rfind('. ', 0, LIMITE)
        corpo = corpo[:corte + 1] if corte > 0 else corpo[:LIMITE]
    return corpo


async def gerar(nome, voz, rate, pitch, texto):
    destino = os.path.join('saida_narracao', f'{nome}.mp3')
    for tentativa in (1, 2, 3):
        try:
            await edge_tts.Communicate(texto, voz, rate=rate, pitch=pitch).save(destino)
            print('ok', nome, os.path.getsize(destino) // 1024, 'KB')
            return
        except Exception as e:
            print('falhou', nome, tentativa, str(e)[:120])
            await asyncio.sleep(3)


async def main():
    os.makedirs('saida_narracao', exist_ok=True)
    texto = texto_para_voz(ARQUIVO)
    open('saida_narracao/texto_usado.txt', 'w', encoding='utf-8').write(texto)
    print('texto:', len(texto), 'caracteres')
    for nome, voz, rate, pitch in VARIACOES:
        await gerar(nome, voz, rate, pitch, texto)

asyncio.run(main())
