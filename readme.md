 # Aniversariantes do GP

Aplicacao em Streamlit para listar aniversariantes com dados vindos do Firestore.

## Requisitos

- Python 3.10+ (recomendado)
- Conta/credenciais do Firebase com acesso ao Firestore

## Instalacao do Python

1. Instale o Python pelo site oficial: https://www.python.org/downloads/
2. Confirme a instalacao:

```bash
python3 --version
```

No Windows, use `py --version`.

## Criar ambiente virtual

Na raiz do projeto:

```bash
python3 -m venv .venv
```

Ative o ambiente:

- macOS/Linux:

```bash
source .venv/bin/activate
```

- Windows (PowerShell):

```powershell
.\.venv\Scripts\Activate.ps1
```

## Instalar dependencias

```bash
pip install -r requirements.txt
```

## Configurar credenciais do Firebase

A aplicacao usa o Firestore. Existem duas formas de configurar as credenciais:

1. Arquivo local (padrao)
   - Coloque a chave de servico em `secrets/key.json`
2. Variavel de ambiente
   - Defina `FIREBASE_SERVICE_ACCOUNT_JSON` com o JSON completo da chave

Opcionalmente, voce pode definir a colecao de membros com:

```bash
export FIRESTORE_MEMBERS_COLLECTION="membros_gp"
```

Se nao definir, a aplicacao tenta nomes comuns de colecao automaticamente.

## Executar a aplicacao

```bash
streamlit run main.py
```

Abra no navegador: http://localhost:8501
