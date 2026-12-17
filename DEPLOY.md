# Operação do EPG no GitHub Actions

## Antes da primeira publicação

O repositório precisa ter o GitHub Actions habilitado. A branch de publicação é a `main`. Em um fork, confirme que o agendamento está ativo. Para execução manual, entre com uma conta que possa gravar no repositório.

O [workflow de CI](.github/workflows/ci.yml) lê o código, instala o ambiente, executa Ruff e pip-audit e roda a suíte isolada. A CI também é chamada pelo [workflow de atualização](.github/workflows/update_epg.yml) antes do download real.

Somente o job `update-epg` solicita `contents: write` para criar a release e gravar o status. O checkout não guarda credenciais. O job usa o token temporário do GitHub. Mantenha o padrão de leitura nas configurações gerais. A automação dispensa tokens pessoais e aprovação de pull requests pelo bot.

Se a política da branch bloquear o push de status, preserve a proteção. Confira se a release já foi publicada e planeje uma alternativa para o status antes de tentar novamente.

## Modos de publicação

Em **Settings > Secrets and variables > Actions > Variables**, a variável de repositório `EPG_PUBLICATION` controla as próximas execuções da nova versão do workflow.

| Valor | Comportamento |
|---|---|
| Ausente ou vazio | Prévia da otimização no runner, sem publicar nem atualizar o status público. O monitor da última versão pública continua ativo. |
| `original` | Permite redistribuir XML e gzip originais após confirmar os direitos e as atribuições aplicáveis. |
| `compact` | Permite publicar o XML otimizado e o gzip correspondente após confirmar também a adaptação e testar os players. |

Outro valor encerra a execução com erro. A variável registra uma escolha operacional. Confirme os direitos separadamente com os titulares e inclua atribuições exigidas antes de habilitar a publicação. A MIT do software não licencia a grade. Sem confirmação, mantenha a prévia e use o downloader local diretamente com a fonte, conforme seus termos.

Para validar o modo compacto, execute `python epg_downloader.py --compact` em uma cópia separada. Compare com o modo padrão usando a mesma grade. Confira carregamento, textos acentuados, fusos, canais, horários, replay e o gzip nos players utilizados. O otimizador relê o gzip em blocos. Se detectar texto misto ou CDATA direto em um dos três tipos de contêiner, preserva os espaços daquele tipo no documento inteiro. Não remove formatação em descendentes com texto. Revalida o XML ao gerar o gzip e compara os bytes descompactados por SHA-256.

Para suspender novas publicações, remova a variável antes da próxima execução. Para voltar ao formato original, use `original` somente se autorizado e se o XML couber no limite. Essas escolhas não removem versões já disponíveis. Revise separadamente os direitos do histórico.

## Verificação local

Use Python 3.12. Na raiz do projeto, execute cada comando após o sucesso do anterior.

```powershell
python -m pip install -r requirements.txt
```

```powershell
python -m pip check
```

```powershell
python -m unittest discover -s tests -v
```

A suíte usa HTTP local, arquivos temporários e uma execução do módulo em outro processo. Não acessa a fonte pública. Para consultar a disponibilidade do provedor, use o diagnóstico separado.

```powershell
python test_epg.py
```

O comando abaixo realiza um download real. Reserve espaço para o gzip, o XML e seu backup, além das versões já presentes.

```powershell
python epg_downloader.py
```

## Publicação e verificação

1. Abra **Actions > Atualizar EPG Automaticamente > Run workflow** e selecione `main`. O agendamento diário permanece às 10h UTC (7h de Brasília). O horário efetivo pode variar.
2. Acompanhe os jobs de validação e publicação. Um push inicia a CI, sem gerar uma release.
3. Em prévia, confira a entrada e a saída nos logs. Com publicação habilitada, confira se a [última release](https://github.com/dgomp/epg-iptv/releases/latest) e o [status da main](https://raw.githubusercontent.com/dgomp/epg-iptv/main/epg_status.txt) coincidem. Novas releases usam `epg_latest.xml` e `epg_latest.xml.gz`. A versão legada pode permanecer com gzip datado até o XML mudar.
4. Acompanhe o tamanho do XML. O GitHub exige [menos de 2 GiB por arquivo](https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases). Se o XML ultrapassar o limite, decida como hospedar o XML antes de trocar o endereço usado pelos players.

O workflow compara o SHA-256 e o tamanho do XML atual com o anexo publicado somente após validar a grade baixada. Se o XML coincidir e o gzip corresponder ao arquivo local ou ao par verificado anteriormente, mantém a release e renova o status. Se o XML mudar, envia os dois arquivos para um novo rascunho, confere nomes, tamanhos, estados e hashes retornados pela API e só então o publica como `latest`. Confere novamente a release pública antes do commit de status.

Se a API falhar, faltarem hashes ou o gzip não puder ser confirmado para um XML idêntico, investigue os anexos. Uma falha antes da promoção pode deixar um rascunho para inspeção. Não há exclusão ou sobrescrita de releases. Depois da promoção, falhas na consulta ou no push de status exigem conferir a versão pública. Inicie uma nova execução com a `main` atualizada após corrigir a causa.

## Monitoramento

O workflow **Monitorar publicação do EPG** roda às 00h23, 06h23, 12h23 e 18h23 UTC. Para validar após o primeiro push, abra o workflow em Actions e use **Run workflow** na `main`. Ele lê os metadados públicos da release sem baixar o guia. Também é possível testar localmente com o GitHub CLI autenticado.

```powershell
gh api repos/dgomp/epg-iptv/releases/latest | python monitor_epg.py
```

| Sinal | Como interpretar |
|---|---|
| Aviso de tamanho | A partir de 90% de 2 GiB, acompanhe o crescimento. Em 95%, o aviso é crítico. Prepare hospedagem alternativa para o XML completo. Em 2 GiB a publicação é bloqueada. |
| Monitor com falha | Verifique se houve 36 horas sem verificação pública válida, divergência de tag, nome, tamanho ou SHA-256, anexos incompletos ou erro na API. Confira também se a publicação está desativada. |
| Programação sem horários atuais | Confira se há algum programa em andamento ou com início nas próximas 24 horas. O formato verificado é `AAAAMMDDhhmmss ±hhmm`, com UTC quando não há fuso. Sem horário final, só um início a partir do instante da validação e antes do fim da janela é aceito. |

Os alertas aparecem no Actions. O recebimento de notificações depende das configurações da conta. O monitor usa o próprio GitHub Actions e pode atrasar ou deixar de executar se o serviço ou o agendamento estiver desativado. O limite de 36 horas inclui uma margem de 12 horas sobre o ciclo diário. O monitor detecta a falha na próxima consulta.

O registro `epg_check.json` na `main` vincula a última verificação bem-sucedida à tag e aos dois anexos. O monitor aceita a data de publicação como referência antes de existir esse arquivo. Um registro presente, mas inválido, provoca falha. A atualidade do conteúdo é testada no download diário, inclusive em duplicatas. O monitor de seis horas verifica metadados. A prévia não renova a validade da grade pública.

## Retenção

As duas simulações apenas listam candidatos e somam bytes nominais. Não há comando de exclusão. O total não mede espaço físico, cobrança ou folga para o próximo anexo.

Localmente, o padrão é sete dias. A lista considera trios datados de XML, gzip e backup, todos antigos e não vazios, com XML e backup do mesmo tamanho. Preserva o ativo e reserva o conjunto completo mais recente entre os demais. A listagem não comprova a restauração. Confira os backups antes de tomar qualquer decisão.

```powershell
python retention.py
```

Para releases, use o GitHub CLI autenticado. Execute o segundo comando somente se o primeiro retornar a tag pública atual. O exemplo mantém as 30 versões elegíveis mais recentes, a atual e uma referência histórica de exemplo. Ajuste `--protect` para as tags realmente usadas e repita a opção para cada uma.

```powershell
$atual = gh api repos/dgomp/epg-iptv/releases/latest --jq .tag_name
```

```powershell
gh api --paginate --slurp 'repos/dgomp/epg-iptv/releases?per_page=100' | python retention.py --latest $atual --keep 30 --protect epg-501
```

O inventário descarta da seleção rascunhos, pré-releases, tags fora do padrão e anexos inesperados. Ele não descobre links históricos externos. Revise essas referências e obtenha autorização explícita antes de qualquer exclusão.

## Recuperação e manutenção

- O download faz até três tentativas em falhas de conexão, timeout, transferência interrompida e HTTP 408, 429, 500, 502, 503 ou 504. A espera padrão é de 2 e 4 segundos. Um `Retry-After` válido pode ampliar a espera. Acima de 60 segundos, a execução é interrompida. Erros de certificado, redirecionamentos e conteúdo inválido não são repetidos.

- Se o download, a descompactação ou a validação falhar, confira os logs e a disponibilidade da fonte. A etapa de publicação será ignorada. O XML local anterior continua disponível quando já existia.
- A release e o commit de status são etapas distintas. Se só o commit falhar, verifique a release antes de repetir o processo. Confira as políticas da branch e se a `main` avançou durante a execução. Evite forçar o push.
- Depois de corrigir um workflow, inicie uma nova execução em `main`. A opção de repetir uma execução antiga usa o commit original.
- URL, tempo de espera, limites e retenção dos XMLs locais ficam em [config.py](config.py). O cron e a versão do Python ficam nos workflows. Verifique os dois arquivos ao trocar a versão do Python.
- As dependências de execução estão em [requirements.txt](requirements.txt) com versões e hashes. Para atualizar, confira os hashes dos pacotes no PyPI, mantenha os arquivos compatíveis com Linux e Windows, rode a CI e revise a mudança em commit próprio. A auditoria cobre os pacotes do ambiente da aplicação. As ferramentas de CI são instaladas à parte.
- O [Dependabot](.github/dependabot.yml) consulta o pip e as GitHub Actions semanalmente. Revise as propostas e os resultados da CI antes de integrar. A configuração não habilita integração automática. As ferramentas instaladas diretamente por comandos no YAML precisam de acompanhamento manual.
- Ao atualizar uma Action, confira o SHA completo no repositório oficial, a versão indicada no comentário e as mudanças de permissões e runtime. Revalide os workflows afetados.
