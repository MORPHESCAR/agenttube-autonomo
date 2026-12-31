# Mentes Inspiradoras: automação do canal

Mensagens bíblicas no YouTube e no Instagram, e o blog em mentesinspiradoras.com.br.

## O que roda
| Fluxo | O que faz |
|---|---|
| Publicar Video Diario | 10h e 22h de Brasília, disparado pelo cron-job.org. Publica no YouTube com trava contra repetição |
| Instagram | Envia o Reel do dia pelo Buffer, com trava própria |
| Estudo biblico do dia, Fotos do blog | Textos, narração, fotos e páginas do blog (`blog/` gera `docs/`) |
| Exportar métricas, Medir experimento, Relatório diário | Só leem números |
| Diretor do Canal, Diretor de Alcance | Análise, socorro de falha da publicação, playlists e descrições |

## Quem vigia
| Agente | Papel |
|---|---|
| Plantão técnico (`plantao.py`) | Procura falhas, inclusive em execução verde. Refaz o que é seguro e mantém a Issue "Plantão técnico" |
| Vigia de publicação (`vigia_publicacao.py`) | Confere se cada horário do vídeo rodou |
| Auditor (`auditor.py`) | Semanal: segurança, travas e saúde do código |
| Guardião (`guardiao.py`) | Contas estranhas, cópias e chaves expostas |

## Regras que não mudam
A trava contra repetição nunca é afrouxada. Abertura com o logo e tela final de inscrição ficam em todo vídeo longo. Nada entra na main entre 9h30 e 11h nem entre 21h30 e 23h. Nenhuma chave em arquivo, Issue ou comentário. Decisões em `estrategia/notas/decisoes-muse-claude.md`.
