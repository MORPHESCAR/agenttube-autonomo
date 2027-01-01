import sys, subprocess; sys.path.insert(0,'blog')
from pathlib import Path
import foto_real as f
for nome,termo,n in [
 ("quando-a-tempestade-revela-o-nosso-medo-de-perder-o-controle","rainbow field",5324147),
 ("quando-a-nossa-inadequacao-quer-nos-afastar-de-jesus","fishing boat lake",9784921),
 ("quando-a-alma-se-abate-e-o-coracao-precisa-aprender-a-conversar","deer stream",7113562),
 ("estudo-genesis-2","orchard sunlight",4452538),("estudo-genesis-10","world map old",2946959),
 ("estudo-genesis-12","camel caravan desert",4134934),("estudo-genesis-13","sheep flock hills",10549870)]:
    print(nome, f.garantir(nome,[termo],n))
# prova do caminho automático: texto novo, sem ninguém escolhendo
reg=f.REGISTRO.read_text(); Path('auto').mkdir(exist_ok=True)
for i,t in enumerate([["family dinner table","bread table"],["zzzz qqqq"],["man praying church"],["shepherd sheep field"],["old city stone street"],["storm sea boat"]]):
    print(t, f.garantir(f"auto-{i}",t)); (f.AQUI/'img'/f'auto-{i}.jpg').rename(f'auto/{i}.jpg')
f.REGISTRO.write_text(reg)
