# 📺 EPG IPTV - Atualizador Automático

[![GitHub Actions](https://img.shields.io/badge/GitHub%20Actions-Automático-blue?style=flat-square)](https://github.com/dgomp/epg-iptv/actions)
[![Python](https://img.shields.io/badge/Python-3.12-green?style=flat-square)](https://python.org)
[![License](https://img.shields.io/badge/License-MIT-yellow?style=flat-square)](LICENSE)

## 🎯 Descrição

Este projeto automatiza o download e atualização de arquivos EPG (Electronic Program Guide) para sistemas IPTV. O sistema baixa automaticamente o arquivo EPG mais recente do [epgshare01.online](https://epgshare01.online/epgshare01/epg_ripper_ALL_SOURCES1.xml.gz) e disponibiliza via GitHub Releases para fácil acesso.

## ✨ Características

- **🔄 Atualização Automática**: Executa diariamente às 7:00 GMT-3 (10:00 UTC) via GitHub Actions
- **📦 Download Inteligente**: Baixa e descomprime arquivos .gz automaticamente
- **🚀 GitHub Releases**: Disponibiliza arquivos EPG via Releases automáticos
- **💾 Sistema de Backup**: Mantém histórico de versões anteriores
- **📝 Logging Completo**: Registra todas as operações para auditoria
- **🔗 Arquivo Sempre Atualizado**: Sempre disponível no release mais recente

## 🚀 Como Funciona

1. **Agendamento**: O GitHub Actions executa o script diariamente às 7:00 GMT-3
2. **Download**: Baixa o arquivo EPG comprimido do servidor
3. **Processamento**: Descomprime o arquivo e cria backup
4. **Release**: Cria automaticamente um GitHub Release com os arquivos EPG
5. **Disponibilização**: Arquivos ficam acessíveis para download direto

## 📁 Estrutura do Projeto

```
epg-iptv/
├── .github/
│   └── workflows/
│       ├── ci.yml                  # Verificações em ambiente isolado
│       ├── monitor_epg.yml         # Acompanhamento da última release
│       └── update_epg.yml          # Workflow automático com Releases
├── config.py                      # Fonte, limites e diretórios locais
├── epg_downloader.py              # Download, backup e substituição do link
├── xmltv.py                       # Validação incremental do guia
├── monitor_epg.py                 # Tamanho do XML e idade da release
├── tests/                         # Testes isolados com servidor local
├── requirements.txt                # Dependências Python
├── epg_status.txt                 # Status da última atualização
└── README.md                      # Este arquivo
```

## 📥 Como Acessar o EPG

### **🚀 Link Direto para Download (RECOMENDADO):**
```
https://github.com/dgomp/epg-iptv/releases/latest/download/epg_latest.xml
```

### **📋 GitHub Releases:**
- **Releases:** https://github.com/dgomp/epg-iptv/releases
- **Mais recente:** https://github.com/dgomp/epg-iptv/releases/latest
- **Arquivo EPG:** `epg_latest.xml` disponível para download

### **📊 Status da Atualização:**
- **Arquivo de status:** https://raw.githubusercontent.com/dgomp/epg-iptv/main/epg_status.txt
- **Informações:** Data, hora e tamanho da última atualização

## 🎯 Uso Rápido

### **Para Sistemas IPTV:**
1. **Copie o link direto:**
   ```
   https://github.com/dgomp/epg-iptv/releases/latest/download/epg_latest.xml
   ```
2. **Cole no seu player IPTV** (VLC, Kodi, Tivimate, etc.)
3. **O EPG será sempre atualizado** automaticamente

### **Para Aplicações Web/API:**
```javascript
// JavaScript
fetch('https://github.com/dgomp/epg-iptv/releases/latest/download/epg_latest.xml')
  .then(response => response.text())
  .then(epgData => {
    // Usar dados do EPG
    console.log('EPG atualizado:', epgData);
  });
```

## 📊 Informações dos Arquivos

- **Formato:** XML (EPG padrão)
- **Tamanho do XML** variável, registrado em bytes no arquivo `epg_status.txt` a cada atualização bem-sucedida
- **Fonte:** epgshare01.online
- **Atualização:** Diária às 7:00 GMT-3
- **Disponibilidade:** 24/7 via GitHub Releases

## 🛠️ Instalação e Uso

### Pré-requisitos

- Python 3.12 para reproduzir o ambiente da automação
- Acesso à internet
- Conta no GitHub (para automação)

### Instalação Local

1. **Clone o repositório:**
   ```bash
   git clone https://github.com/dgomp/epg-iptv.git
   cd epg-iptv
   ```

2. **Instale as dependências:**
   ```bash
   pip install -r requirements.txt
   ```

3. **Execute o script:**
   ```bash
   python epg_downloader.py
   ```

### Configuração Automática

O projeto já está configurado para executar automaticamente via GitHub Actions. Para ativar:

1. **Fork ou clone** este repositório para sua conta GitHub
2. **Habilite GitHub Actions** no repositório
3. Confira as [permissões e a execução manual](DEPLOY.md).

### Testes e publicação

Execute a suíte sem acessar o provedor, após instalar as dependências.

```bash
python -m unittest discover -s tests -v
```

O [workflow de CI](.github/workflows/ci.yml) verifica o código com Ruff, audita as dependências resolvidas com pip-audit e roda os testes em pull requests e alterações na `main`. Uma alteração exclusiva em `epg_status.txt` não inicia a CI por push.

A [atualização do guia](.github/workflows/update_epg.yml) também exige a aprovação desses testes. Apenas o job de publicação na `main` tem permissão de escrita. O agendamento e a execução manual compartilham uma fila para evitar publicações simultâneas.

### Integridade do guia

O download é feito em blocos. O script exige HTTP 200 sem redirecionamento e limita o gzip a 512 MiB. O XML deve ter menos de 2 GiB, respeitando o [limite por arquivo do GitHub Releases](https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases).

A validação exige XML bem formado, raiz `tv`, pelo menos um canal com identificador e um programa com atributo `channel` em andamento ou com início nas próximas 24 horas. O guia pode incluir programas antigos. A verificação não garante a cobertura de todos os canais. Declarações DTD são recusadas.

Em falhas temporárias de rede ou do servidor, o download pode ser repetido até duas vezes. Cada tentativa recomeça do primeiro byte. Se todas falharem ou a programação estiver desatualizada, o processo termina com erro antes da publicação.

O arquivo `epg_latest.xml` só é substituído após validação e backup. Em uma falha tratada, os arquivos incompletos da tentativa são removidos. No Windows, o diretório precisa aceitar links físicos. Reserve espaço para o gzip e duas cópias do XML. A limpeza automática cobre os XMLs locais antigos em `epg_files/`. Os arquivos compactados e backups locais permanecem, então acompanhe o uso de disco.

## 🔧 Configuração

### Personalizar URL do EPG

Edite a chave `url` de `EPG_CONFIG` em [config.py](config.py). Escolha uma fonte HTTPS confiável que forneça diretamente o gzip.

```python
EPG_CONFIG["url"] = "https://exemplo.org/guia.xml.gz"
```

### Alterar Frequência de Atualização

Edite o arquivo `.github/workflows/update_epg.yml` e modifique o cron:

```yaml
- cron: '0 10 * * *'  # Diário às 7:00 GMT-3 (10:00 UTC)
- cron: '0 */6 * * *'  # A cada 6 horas
- cron: '0 6,18 * * *' # 2x por dia
```

## 📊 Monitoramento

O [monitor independente](.github/workflows/monitor_epg.yml) consulta a última release a cada seis horas. Ele falha se a publicação tiver 36 horas ou mais ou se faltar o XML ou o gzip completo. Ao atingir 95% do limite de 2 GiB, o GitHub Actions exibe um aviso de tamanho. Veja [como interpretar os alertas](DEPLOY.md#monitoramento).

O [Dependabot](.github/dependabot.yml) verifica semanalmente as dependências Python e as Actions. As atualizações propostas passam por revisão e CI.

### Status da Atualização

- **Arquivo de status:** `epg_status.txt` com informações detalhadas
- **GitHub Releases:** Histórico de todas as versões disponibilizadas
- **GitHub Actions:** Logs de execução e status das operações

### GitHub Actions

Acesse a aba "Actions" no seu repositório para:
- Ver histórico de execuções
- Executar manualmente
- Verificar logs de erro
- Monitorar performance

## 🚨 Solução de Problemas

### Falha em “Configurar Python”

O [workflow](.github/workflows/update_epg.yml) usa Ubuntu 26.04 x64 e Python 3.12.
Antes de trocar a imagem ou o Python, confira a combinação no [manifesto do GitHub](https://github.com/actions/python-versions/blob/main/versions-manifest.json).
Após enviar uma correção para a branch `main`, use **Actions > Atualizar EPG Automaticamente > Run workflow** e selecione `main`. Reexecutar uma tentativa antiga usa o commit original.

### Erro de Download

- Verifique conectividade com a internet
- Confirme se a URL do EPG está acessível
- Verifique logs para detalhes do erro

### Erro de Permissões

- Configure corretamente as permissões do GitHub Actions
- Verifique se o repositório permite criação de Releases

### Arquivos Não Atualizados

- Verifique se o GitHub Actions está ativo
- Confirme se o cron está configurado corretamente
- Execute manualmente via "workflow_dispatch"

## 🤝 Contribuição

Contribuições são bem-vindas! Para contribuir:

1. Fork o projeto
2. Crie uma branch para sua feature
3. Commit suas mudanças
4. Push para a branch
5. Abra um Pull Request

## 📄 Licença

Este projeto está licenciado sob a Licença MIT - veja o arquivo [LICENSE](LICENSE) para detalhes.

## 🙏 Agradecimentos

- [epgshare01.online](https://epgshare01.online) por fornecer os dados EPG
- GitHub por fornecer a infraestrutura de Actions e Releases

## 📞 Suporte

- **Issues**: [GitHub Issues](https://github.com/dgomp/epg-iptv/issues)
- **Discussions**: [GitHub Discussions](https://github.com/dgomp/epg-iptv/discussions)
- **Releases**: [GitHub Releases](https://github.com/dgomp/epg-iptv/releases)

---

⭐ **Se este projeto foi útil, considere dar uma estrela!**
