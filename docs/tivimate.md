# TiviMate em várias TVs

## Cadastrar BR1 e BR2 sem digitar as URLs no controle

Cada QR contém apenas uma URL pública do [EPGShare01](https://epgshare01.online/epgshare01/). Se estiver lendo no celular, use o botão de copiar do bloco de texto. No computador, aponte a câmera do celular para o QR e escolha **Copiar link**, sem baixar o arquivo.

| BR1 | BR2 |
|:---:|:---:|
| ![QR da fonte BR1](BR1.png) | ![QR da fonte BR2](BR2.png) |

**BR1** inclui a ESPN 6 na amostra de 17/12/2026.

```text
https://epgshare01.online/epgshare01/epg_ripper_BR1.xml.gz
```

**BR2** inclui o SporTV 3 na mesma amostra.

```text
https://epgshare01.online/epgshare01/epg_ripper_BR2.xml.gz
```

1. Conecte o celular e a Android TV à mesma rede Wi-Fi. No app Google TV, abra **Controle remoto**, escolha a TV e confirme o código mostrado nela. Consulte o [pareamento pelo Google](https://support.google.com/androidtv/answer/6122465?hl=pt-BR).
2. Na TV, abra **TiviMate > Configurações > EPG > Fontes de EPG > Adicionar fonte**. Selecione o campo da URL.
3. Se o teclado remoto aparecer no celular, cole a URL no celular e confirme. Confira o final `.xml.gz` na TV. A área de transferência da TV pode ser diferente da do celular. Se a versão do controle não oferecer colagem, use a opção de importação M3U abaixo ou um teclado conectado à TV.
4. Repita para a segunda fonte. Em **Configurações > Playlists > sua playlist > Fontes de EPG**, habilite as duas explicitamente. Escolher uma fonte padrão pode deixar outra selecionada na playlist existente.
5. Execute **Atualizar EPG**. Para confirmar, compare o mesmo horário em SporTV 3 HD e H265. Em caso de divergência, abra **Atribuir EPG** e confira qual item está selecionado em cada variante. Preserve as associações que já funcionam.

Os QR codes facilitam copiar endereços. A seleção da playlist e o pareamento são feitos em cada TV. A atualização das grades públicas dispensa o computador ligado.

## Associar canais numa cópia M3U

Use uma lista de canais local em UTF-8 com cabeçalho `#EXTM3U`, linhas `#EXTINF` e atributos entre aspas duplas. Se sua lista vier por URL, obtenha uma cópia privada com o fornecedor. A ferramenta não acessa sua conta Xtream, não lê o banco de dados da TV e não acompanha mudanças posteriores na lista de canais. As grades continuam vindo das URLs cadastradas.

A lista pode conter credenciais. Não a envie ao GitHub, a um encurtador, a um gerador de QR ou ao chat. Use uma pasta local privada. O Git ignora `privado/`, `*.m3u` e `*.m3u8` novos. Isso não protege arquivos já rastreados nem substitui as permissões da pasta.

Na raiz do projeto, com Python 3.12 e as [dependências](../requirements.txt) instaladas, simule usando o caminho do seu arquivo. No PowerShell, por exemplo, para uma lista chamada `canais.m3u` em Downloads:

```powershell
python associar_epg.py "$HOME\Downloads\canais.m3u"
```

O resumo mostra contagens. Somente as duas grades públicas são baixadas. Os endereços dos streams permanecem na lista. Se a simulação terminar com sucesso, gere uma cópia:

```powershell
python associar_epg.py "$HOME\Downloads\canais.m3u" --gerar --incluir-fontes
```

O arquivo `privado/tv-*.m3u` recebe um nome novo. A opção `--incluir-fontes` inclui as duas URLs no atributo `x-tvg-url` do cabeçalho. Se houver fontes declaradas, o comando recusa substituí-las. Nesse caso, retire essa opção e use o cadastro por QR. O reconhecimento de várias URLs no cabeçalho varia por player e versão. Confira a seleção de ambas na playlist.

Transfira a cópia para as TVs por um meio privado, como um pendrive sob seu controle. Importe como **nova playlist M3U** em uma TV primeiro e confira a programação. Guarde a original até validar os canais. Para reverter, volte à playlist anterior. Para receber alterações da lista do fornecedor, processe uma cópia atualizada. Não use um manifesto HLS de segmentos como lista de canais.

### O que a ferramenta associa

- Usa os nomes declarados nas grades das duas fontes, com programação em andamento ou início nas próximas 24 horas. A presença de um canal no XML, sozinha, não basta.
- Ignora diferenças de maiúsculas, espaços e acentos e remove sufixos técnicos separados por espaço, como SD, HD, FHD, H265 e 4K. Assim, `SporTV 3 H265` pode receber `tvg-id="SporTV.3.br"`. Os nomes visíveis e os endereços de reprodução permanecem iguais.
- Preserva números, sinais e regiões. Não associa `Globo Ceará` a `Globo` nem `ESPN 2` a `ESPN`. Se houver IDs concorrentes, conflito com `tvg-name` ou formato desconhecido, mantém a linha original.
- Por padrão preenche apenas IDs ausentes ou vazios. Se IDs do fornecedor impedirem a associação, simule primeiro com `--substituir-desconhecidos`. Essa opção permite trocar um ID ausente dos catálogos ativos quando o nome tem correspondência única. Um ID temporariamente sem programação também pode entrar nesse grupo. Não substitui um ID reconhecido de outro canal.

A ferramenta não publica grades nem modifica as releases. Confirme a autorização de uso dos dados e da playlist separadamente da [licença do código](../LICENSE).
