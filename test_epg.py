"""
Script de teste para o EPG Downloader
Verifica se todas as dependências estão funcionando
"""

import importlib
import sys

from config import EPG_CONFIG


def test_imports():
    """Testa se todas as dependências podem ser importadas"""
    required_modules = [
        'requests',
        'gzip',
        'shutil',
        'datetime',
        'logging',
        'os',
        'sys'
    ]
    
    print("🔍 Testando importações...")
    for module in required_modules:
        try:
            importlib.import_module(module)
            print(f"✅ {module} - OK")
        except ImportError as e:
            print(f"❌ {module} - FALHOU: {e}")
            return False
    
    return True

def test_epg_downloader():
    """Testa se a classe EPGDownloader pode ser instanciada"""
    try:
        from epg_downloader import EPGDownloader
        EPGDownloader()
        print("✅ EPGDownloader - Instanciado com sucesso")
        return True
    except (ImportError, KeyError, OSError) as e:
        print(f"❌ EPGDownloader - FALHOU: {e}")
        return False

def test_url_accessibility():
    """Testa se a URL do EPG está acessível"""
    try:
        import requests
        url = EPG_CONFIG["url"]
        
        print(f"🌐 Testando acesso à URL: {url}")
        response = requests.head(url, timeout=10)
        
        if response.status_code == 200:
            print("✅ URL acessível - Status 200")
            return True
        else:
            print(f"⚠️ URL retornou status: {response.status_code}")
            return False
            
    except ImportError:
        print("❌ Instale as dependências de requirements.txt")
        return False
    except requests.RequestException as e:
        print(f"❌ Erro ao acessar URL ({type(e).__name__})")
        return False

def main():
    """Função principal de teste"""
    print("🧪 Iniciando testes do EPG Downloader...\n")
    
    tests = [
        ("Importações", test_imports),
        ("Classe EPGDownloader", test_epg_downloader),
        ("Acessibilidade da URL", test_url_accessibility)
    ]
    
    passed = 0
    total = len(tests)
    
    for test_name, test_func in tests:
        print(f"\n📋 {test_name}:")
        if test_func():
            passed += 1
        print()
    
    print("=" * 50)
    print(f"📊 Resultado dos testes: {passed}/{total} passaram")
    
    if passed == total:
        print("🎉 Todos os testes passaram! O sistema está funcionando.")
        return 0
    else:
        print("⚠️ Alguns testes falharam. Verifique os erros acima.")
        return 1

if __name__ == "__main__":
    sys.exit(main())
