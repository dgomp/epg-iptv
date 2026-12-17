"""
Arquivo de configuração centralizada para o EPG Downloader
"""

RELEASE_LIMIT_BYTES = 2 * 1024**3
RELEASE_WARNING_PERCENT = 90
RELEASE_CRITICAL_PERCENT = 95
MAX_RELEASE_AGE_HOURS = 36

# Configurações da URL do EPG
EPG_CONFIG = {
    'url': 'https://epgshare01.online/epgshare01/epg_ripper_ALL_SOURCES1.xml.gz',
    'timeout': 30,  # Segundos sem receber dados
    'retry_delays': (2, 4),  # Segundos antes da segunda e da terceira tentativa
    'max_retry_after': 60,  # Abortar se o servidor pedir uma espera maior
    'max_gzip_bytes': 512 * 1024**2,
    'max_xml_bytes': 3 * 1024**3,  # Entrada descompactada, antes da otimização
}

# Configurações de diretórios
DIRECTORIES = {
    'epg_files': 'epg_files',  # Diretório para arquivos EPG
    'backups': 'backups',      # Diretório para backups
}

# Apenas simulação de retenção
CLEANUP_CONFIG = {
    'keep_days': 7,
    'keep_releases': 30,
}

# Configurações de logging
LOGGING_CONFIG = {
    'level': 'INFO',
    'format': '%(asctime)s - %(levelname)s - %(message)s',
    'file': 'epg_download.log',
}
