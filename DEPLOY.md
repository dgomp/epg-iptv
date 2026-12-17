# Operação do EPG no GitHub Actions

## Antes da primeira publicação

O repositório precisa ter o GitHub Actions habilitado. A branch de publicação é a `main`. Em um fork, confirme que o agendamento está ativo. Para execução manual, entre com uma conta que possa gravar no repositório.

O [workflow de CI](.github/workflows/ci.yml) lê o código, instala o ambiente, executa Ruff e pip-audit e roda a suíte isolada. A CI também é chamada pelo [workflow de atualização](.github/workflows/update_epg.yml) antes do download real.

Somente o job `update-epg` solicita `contents: write` para criar a release e gravar o status. O checkout não guarda credenciais. O job usa o token temporário do GitHub. Mantenha o padrão de leitura nas configurações gerais. A automação dispensa tokens pessoais e aprovação de pull requests pelo bot.

Se a política da branch bloquear o push de status, preserve a proteção. Confira se a release já foi publicada e planeje uma alternativa para o status antes de tentar novamente.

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
3. Confira se a [última release](https://github.com/dgomp/epg-iptv/releases/latest) tem o XML e o gzip da nova execução. Verifique se o tamanho do XML corresponde ao [status da main](https://raw.githubusercontent.com/dgomp/epg-iptv/main/epg_status.txt).
4. Acompanhe o tamanho do XML. O GitHub exige [menos de 2 GiB por arquivo](https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases). Se o XML ultrapassar o limite, decida como hospedar o XML antes de trocar o endereço usado pelos players.

## Monitoramento

O workflow **Monitorar publicação do EPG** roda às 00h23, 06h23, 12h23 e 18h23 UTC. Para validar após o primeiro push, abra o workflow em Actions e use **Run workflow** na `main`. Ele lê os metadados públicos da release sem baixar o guia. Também é possível testar localmente com o GitHub CLI autenticado.

```powershell
gh api repos/dgomp/epg-iptv/releases/latest | python monitor_epg.py
```

| Sinal | Como interpretar |
|---|---|
| Aviso de tamanho | A partir de 95% de 2 GiB, planeje uma alternativa de hospedagem para o XML. O aviso não impede a publicação abaixo do limite. |
| Monitor com falha | Verifique se há 36 horas ou mais sem release, anexos incompletos ou erro ao consultar a API. Confira os logs de **Atualizar EPG Automaticamente**. |
| Programação sem horários atuais | Confira se há algum programa em andamento ou com início nas próximas 24 horas. O formato verificado é `AAAAMMDDhhmmss ±hhmm`, com UTC quando não há fuso. Sem horário final, só um início a partir do instante da validação e antes do fim da janela é aceito. |

Os alertas aparecem no Actions. O recebimento de notificações depende das configurações da conta. O monitor usa o próprio GitHub Actions e pode atrasar ou deixar de executar se o serviço ou o agendamento estiver desativado. O limite de 36 horas inclui uma margem de 12 horas sobre o ciclo diário. O monitor detecta a falha na próxima consulta.

## Recuperação e manutenção

- O download faz até três tentativas em falhas de conexão, timeout, transferência interrompida e HTTP 408, 429, 500, 502, 503 ou 504. A espera padrão é de 2 e 4 segundos. Um `Retry-After` válido pode ampliar a espera. Acima de 60 segundos, a execução é interrompida. Erros de certificado, redirecionamentos e conteúdo inválido não são repetidos.

- Se o download, a descompactação ou a validação falhar, confira os logs e a disponibilidade da fonte. A etapa de publicação será ignorada. O XML local anterior continua disponível quando já existia.
- A release e o commit de status são etapas distintas. Se só o commit falhar, verifique a release antes de repetir o processo. Confira as políticas da branch e se a `main` avançou durante a execução. Evite forçar o push.
- Depois de corrigir um workflow, inicie uma nova execução em `main`. A opção de repetir uma execução antiga usa o commit original.
- URL, tempo de espera, limites e retenção dos XMLs locais ficam em [config.py](config.py). O cron e a versão do Python ficam nos workflows. Verifique os dois arquivos ao trocar a versão do Python.
- As dependências de execução estão em [requirements.txt](requirements.txt) com versões e hashes. Para atualizar, confira os hashes dos pacotes no PyPI, mantenha os arquivos compatíveis com Linux e Windows, rode a CI e revise a mudança em commit próprio. A auditoria cobre os pacotes do ambiente da aplicação. As ferramentas de CI são instaladas à parte.
- O [Dependabot](.github/dependabot.yml) consulta o pip e as GitHub Actions semanalmente. Revise as propostas e os resultados da CI antes de integrar. A configuração não habilita integração automática. As ferramentas instaladas diretamente por comandos no YAML precisam de acompanhamento manual.
- Ao atualizar uma Action, confira o SHA completo no repositório oficial, a versão indicada no comentário e as mudanças de permissões e runtime. Revalide os workflows afetados.
