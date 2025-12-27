import os

import streamlit as st
import pandas as pd
from datetime import datetime, timedelta, date
from typing import Any, Iterable, Optional

from utils.firebase_utils import init_firestore

st.set_page_config(page_title="Aniversariantes do GP", page_icon="🎉", layout="wide")

# -------------------------
# Dicionário para meses em português
# -------------------------
MESES_PT = {
    "January": "Janeiro",
    "February": "Fevereiro",
    "March": "Março",
    "April": "Abril",
    "May": "Maio",
    "June": "Junho",
    "July": "Julho",
    "August": "Agosto",
    "September": "Setembro",
    "October": "Outubro",
    "November": "Novembro",
    "December": "Dezembro",
}

# Gerar avatar com base no nome da pessoa
def gerar_avatar(nome):
    return f"https://api.dicebear.com/7.x/adventurer/svg?seed={nome}"
    
# Carregar dados (sem cache para sempre recarregar)
def carregar_dados():
    db = init_firestore()

    colecao_configurada = os.getenv("FIRESTORE_MEMBERS_COLLECTION")
    try:  # Streamlit lança exceção quando não há secrets configurado
        secrets_obj = getattr(st, "secrets", None)
    except Exception:  # pragma: no cover - ausência de secrets
        secrets_obj = None
    if secrets_obj is not None:
        try:
            colecao_configurada = secrets_obj.get("FIRESTORE_MEMBERS_COLLECTION")
        except Exception:  # pragma: no cover - compatibilidade com AttrDict sem .get
            try:
                colecao_configurada = secrets_obj["FIRESTORE_MEMBERS_COLLECTION"]
            except Exception:
                colecao_configurada = None
    colecoes_para_tentar: Iterable[str] = [
        colecao_configurada,
        "membros_gp",
        "membros",
        "members",
    ]

    dados = []
    colecoes_visitadas = []
    for nome_colecao in filter(None, colecoes_para_tentar):
        colecoes_visitadas.append(nome_colecao)
        registros_validos = _coletar_documentos(
            db.collection(nome_colecao), dados
        )
        if registros_validos:
            break

    if not dados:
        try:
            for colecao in db.collections():
                nome_colecao = getattr(colecao, "id", "<desconhecida>")
                if nome_colecao in colecoes_visitadas:
                    continue
                colecoes_visitadas.append(nome_colecao)
                registros_validos = _coletar_documentos(colecao, dados)
                if registros_validos:
                    break
        except Exception:
            pass

    df = pd.DataFrame(dados, columns=["NOME", "DATA NASCIMENTO", "EQUIPE"])
    if df.empty:
        return df

    df["DATA NASCIMENTO"] = pd.to_datetime(df["DATA NASCIMENTO"], errors="coerce")
    df = df.dropna(subset=["DATA NASCIMENTO", "NOME"])
    df = df.drop_duplicates(subset=["NOME", "DATA NASCIMENTO"])
    df["EQUIPE"] = df["EQUIPE"].apply(_normalizar_equipe)
    df["AVATAR"] = df["NOME"].apply(gerar_avatar)
    return df


def _extrair_nome(registro: dict) -> Optional[str]:
    candidatos = [
        registro.get("NOME"),
        registro.get("nome"),
        registro.get("Nome"),
        registro.get("NOME COMPLETO"),
        registro.get("nome_completo"),
        registro.get("nomeCompleto"),
        registro.get("full_name"),
        registro.get("fullName"),
    ]
    for candidato in candidatos:
        if isinstance(candidato, str) and candidato.strip():
            return candidato.strip()
    return None


def _extrair_data_nascimento(registro: dict) -> Optional[datetime]:
    from google.cloud.firestore_v1 import SERVER_TIMESTAMP
    # Possíveis chaves com a data de nascimento
    candidatos = [
        registro.get("DATA NASCIMENTO"),
        registro.get("data_nascimento"),
        registro.get("dataNascimento"),
        registro.get("dataNascimentoGp"),
        registro.get("data_de_nascimento"),
        registro.get("nascimento"),
        registro.get("birthdate"),
        registro.get("birthDate"),
        registro.get("birthday"),
        registro.get("dt_nascimento"),
    ]

    for candidato in candidatos:
        if candidato is None or candidato is SERVER_TIMESTAMP:
            continue

        # Firestore Timestamp já é aceito pelo pandas
        if isinstance(candidato, datetime):
            return _para_datetime_naive(candidato)
        if isinstance(candidato, date):
            return datetime.combine(candidato, datetime.min.time())
        if hasattr(candidato, "to_datetime"):
            return _para_datetime_naive(candidato.to_datetime())
        if isinstance(candidato, str):
            convertido = pd.to_datetime(candidato, errors="coerce")
            if pd.notnull(convertido):
                return _para_datetime_naive(convertido.to_pydatetime())

    return None


def _para_datetime_naive(valor: datetime) -> datetime:
    if valor.tzinfo is not None:
        return valor.replace(tzinfo=None)
    return valor


def _extrair_equipe(registro: dict) -> Optional[str]:
    candidatos = [
        registro.get("EQUIPE"),
        registro.get("equipe"),
        registro.get("Equipe"),
        registro.get("EQUIPE DE PROJETO"),
        registro.get("equipeProjeto"),
        registro.get("equipe_projeto"),
        registro.get("team"),
        registro.get("projectTeam"),
        registro.get("grupo"),
    ]

    for candidato in candidatos:
        if isinstance(candidato, str) and candidato.strip():
            return candidato.strip()
        if isinstance(candidato, list):
            texto = ", ".join(str(item).strip() for item in candidato if str(item).strip())
            if texto:
                return texto
    return None


def _normalizar_equipe(valor: Any) -> str:
    if isinstance(valor, list):
        combinado = ", ".join(str(item).strip() for item in valor if str(item).strip())
        if combinado:
            return combinado
        return "Equipe não informada"
    if isinstance(valor, str):
        texto = valor.strip()
        return texto if texto else "Equipe não informada"
    if valor is None:
        return "Equipe não informada"
    texto = str(valor).strip()
    return texto if texto else "Equipe não informada"


def _coletar_documentos(collection_ref, destino: list) -> int:
    try:
        documentos = list(collection_ref.stream())
    except Exception:
        return 0

    adicionados = 0
    for doc in documentos:
        registro = doc.to_dict() or {}
        nome = _extrair_nome(registro)
        data_nascimento = _extrair_data_nascimento(registro)
        equipe = _extrair_equipe(registro)
        if not nome or data_nascimento is None:
            continue
        destino.append({
            "NOME": nome,
            "DATA NASCIMENTO": data_nascimento,
            "EQUIPE": equipe,
        })
        adicionados += 1
    return adicionados

df = carregar_dados()

if df.empty:
    st.warning("Nenhum aniversariante encontrado no Firestore.")
    st.stop()

hoje = datetime.today()

# Cálculo do próximo aniversário
df["PRÓXIMO ANIVERSÁRIO"] = df["DATA NASCIMENTO"].apply(
    lambda d: d.replace(year=hoje.year) if pd.notnull(d) else pd.NaT
)
df["PRÓXIMO ANIVERSÁRIO"] = df["PRÓXIMO ANIVERSÁRIO"].apply(
    lambda d: d + timedelta(days=365) if pd.notnull(d) and d < hoje else d
)
df["PRÓXIMO ANIVERSÁRIO"] = pd.to_datetime(df["PRÓXIMO ANIVERSÁRIO"], errors="coerce")

df_ordenado = df.sort_values("PRÓXIMO ANIVERSÁRIO")

# 🔔 Notificação automática ao abrir, se houver aniversariante hoje
hoje_str = hoje.strftime('%d-%m')
aniversariantes_hoje = df[df['PRÓXIMO ANIVERSÁRIO'].dt.strftime('%d-%m') == hoje_str]

if not aniversariantes_hoje.empty:
    nomes = ", ".join(aniversariantes_hoje['NOME'])
    st.toast(f"🎉 Hoje é aniversário de {nomes}!", icon="🎂")

# Sidebar
st.sidebar.title("Filtrar")
pagina = st.sidebar.radio("Escolha uma opção:", [
    "✨ Aniversariante do dia",
    "🎊 Próximos aniversariantes",
    "🎂 Aniversariantes do mês",
    "📋 Lista Completa",
])

# CSS 
st.markdown(
    """
    <style>
    .card {
        background: var(--secondary-background-color, #fff);
        padding: 12px;
        border-radius: 15px;
        text-align: center;
        box-shadow: 0 4px 10px rgba(0,0,0,0.08);
        margin-bottom: 30px;
        transition: transform 0.2s ease-in-out;
        color: var(--text-color, inherit);
    }
    .card:hover {
        transform: scale(1.02);
    }
    .nome {
        font-weight: 700;
        font-size: 22px;
        margin-top: 12px;
        color: var(--text-color, inherit);
    }
    .data-aniversario {
        font-size: 18px;
        color: var(--primary-color, inherit);
        margin-top: 8px;
    }
    .linha {
        display: flex;
        align-items: center;
        background: var(--secondary-background-color, #fff);
        border-radius: 10px;
        padding: 12px 15px;
        margin-bottom: 10px;
        box-shadow: 0 1px 3px rgba(0,0,0,0.08);
        color: var(--text-color, inherit);
    }
    .avatar-pequeno {
        border-radius: 15px;
        margin-right: 10px;
    }
    .nome-linha {
        font-weight: 600;
        font-size: 18px;
        flex: 1;
    }
    .equipe-linha {
        font-size: 12px;
        color: var(--text-color, #6b7280);
        margin-top: 2px;
    }
    .data-linha {
        font-size: 20px;
        color: var(--primary-color, inherit);
        min-width: 120px;
        text-align: right;
    }
    .card-dia {
        display: flex;
        flex-direction: column;
        align-items: center;
        gap: 10px;
    }
    .avatar-dia {
        width: 190px;
        border-radius: 50%;
        border: 4px solid var(--primary-color, #DAA520);
    }
    </style>
    """, unsafe_allow_html=True
)

# Página: Próximos aniversariantes
if pagina == "🎊 Próximos aniversariantes":
    st.title("🎉 Aniversariantes mais próximos")
    proximos = df_ordenado.head(3)
    card_cols = st.columns(3)
    for idx, (_, row) in enumerate(proximos.iterrows()):
        with card_cols[idx]:
            st.markdown(
                f"""
                <div class="card">
                    <img src="{row['AVATAR']}" border-radius: 10px; margin-right: 15px; 
                         border: 3px solid var(--text-color, #000000); background-color: var(--background-color, #ffffff); width="170" 
                         style="border-radius: 22%;" />
                    <div class="nome">{row['NOME']}</div>
                    <div class="equipe-linha">Equipe: {row['EQUIPE']}</div>
                    <div class="data-aniversario">🎂 {row['PRÓXIMO ANIVERSÁRIO'].strftime('%d/%m/%Y')}</div>
                </div>
                """, unsafe_allow_html=True
            )

# Página: Aniversariantes do mês
elif pagina == "🎂 Aniversariantes do mês":
    mes_atual = hoje.month
    aniversariantes_mes = df[df["DATA NASCIMENTO"].dt.month == mes_atual]

    mes_atual_en = hoje.strftime("%B")
    mes_atual_pt = MESES_PT[mes_atual_en]
    st.title(f"🎂 Aniversariantes de {mes_atual_pt}")

    if aniversariantes_mes.empty:
        st.info("Não há aniversariantes neste mês.")
    else:
        for i in range(0, len(aniversariantes_mes), 3):
            cols = st.columns(3)
            for idx, (_, row) in enumerate(aniversariantes_mes.iloc[i:i+3].iterrows()):
                with cols[idx]:
                    st.markdown(
                        f"""
                        <div class="card">
                            <img src="{row['AVATAR']}" border-radius: 10px; margin-right: 15px; 
                                 border: 3px solid var(--text-color, #000000); background-color: var(--background-color, #ffffff); width="170" 
                                 style="border-radius: 22%;" />
                            <div class="nome">{row['NOME']}</div>
                            <div class="equipe-linha">Equipe: {row['EQUIPE']}</div>
                            <div class="data-aniversario">🎂 {row['DATA NASCIMENTO'].strftime('%d/%m/%Y')}</div>
                        </div>
                        """, unsafe_allow_html=True
                    )

# Página: Lista completa
elif pagina == "📋 Lista Completa":
    st.title("Lista completa de Aniversariantes do GP")

    col_nome, col_data = st.columns(2)
    with col_nome:
        filtro_nome = st.text_input("Buscar por nome").strip()
    with col_data:
        filtro_data_str = st.text_input("Buscar por data de nascimento (dd/mm/aaaa)").strip()

    df_filtrado = df.copy()

    if filtro_nome:
        df_filtrado = df_filtrado[
            df_filtrado["NOME"].str.contains(filtro_nome, case=False, na=False)
        ]

    data_invalida = False
    if filtro_data_str:
        try:
            data_busca = datetime.strptime(filtro_data_str, "%d/%m/%Y").date()
            df_filtrado = df_filtrado[
                df_filtrado["DATA NASCIMENTO"].dt.date == data_busca
            ]
        except ValueError:
            data_invalida = True

    if data_invalida:
        st.warning("Data inválida. Use o formato dd/mm/aaaa.")

    if df_filtrado.empty:
        st.info("Nenhum membro encontrado com os filtros aplicados.")
    else:
        for _, row in df_filtrado.iterrows():
            aniversario = (
                row["DATA NASCIMENTO"].strftime("%d/%m/%Y")
                if pd.notnull(row["DATA NASCIMENTO"])
                else "Data inválida"
            )
            equipe = row.get("EQUIPE", "Equipe não informada")
            st.markdown(
                f"""
                <div class="linha">
                    <img class="avatar-pequeno" src="{row['AVATAR']}" width="110" height="85" />
                    <div class="nome-linha">{row['NOME']}<div class="equipe-linha">Equipe: {equipe}</div></div>
                    <div class="data-linha">🎂 {aniversario}</div>
                </div>
                """,
                unsafe_allow_html=True
            )


# Página de aniversariante do dia
elif pagina == "✨ Aniversariante do dia":
    if not aniversariantes_hoje.empty:
        st.title("🎉 FELIZ ANIVERSÁRIO!")
        st.balloons()
        if "mostrar_audio" not in st.session_state:
            st.session_state.mostrar_audio = False
        # Botão toggle
        if st.button("Tocar música"):
            st.session_state.mostrar_audio = not st.session_state.mostrar_audio

        # Exibir player se for verdadeiro
        if st.session_state.mostrar_audio:
            st.audio("Aniversario.mp3")

        if len(aniversariantes_hoje) == 1:
            row = aniversariantes_hoje.iloc[0]
            st.markdown(
                f"""
                <div style="display: flex; flex-direction: column; align-items: center; margin-top: 20px;">
                    <img src="{row['AVATAR']}" width="300" style="border-radius: 45%; border: 5px solid var(--primary-color, #daa520);" />
                    <h2 style="margin-top: 10px; color: var(--primary-color, #daa520);">{row['NOME']}</h2>
                    <p class="equipe-linha" style="font-size: 14px; margin: 0;">Equipe: {row['EQUIPE']}</p>
                    <p style="font-size: 18px;">🎂 {row['PRÓXIMO ANIVERSÁRIO'].strftime('%d/%m/%Y')}</p>
                </div>
                """,
                unsafe_allow_html=True
            )
        else:
            for i in range(0, len(aniversariantes_hoje), 3):
                cols = st.columns(3)
                for idx, (_, row) in enumerate(aniversariantes_hoje.iloc[i:i+3].iterrows()):
                    with cols[idx]:
                        st.markdown(
                            f"""
                            <div class="card card-dia">
                                <img class="avatar-dia" src="{row['AVATAR']}" />
                                <div class="nome">{row['NOME']}</div>
                                <div class="equipe-linha">Equipe: {row['EQUIPE']}</div>
                                <div class="data-aniversario">🎂 {row['PRÓXIMO ANIVERSÁRIO'].strftime('%d/%m/%Y')}</div>
                            </div>
                            """,
                            unsafe_allow_html=True
                        )
        # Formulário de felicitações
        st.subheader("💬 Envie sua mensagem de felicitações!")
        with st.form("form_felicitacoes"):
            mensagem = st.text_area("Digite sua mensagem de felicitações:")
            nome = st.text_input("Seu nome (opcional)")
            enviar = st.form_submit_button("Enviar 🎉")

        if enviar:
            if mensagem.strip():
                st.success("Mensagem enviada com sucesso! 🎈")
                st.write("📝 Sua mensagem:")
                st.write(f"💬 {mensagem}")
                if nome.strip():
                    st.write(f"👤 De: {nome}")
            else:
                st.warning("Por favor, digite uma mensagem antes de enviar.")
    else:
        st.markdown(
            """
            <div style="text-align: center; margin-top: 50px;">
                <h2>😢 Nenhum aniversariante hoje</h2>
                <p>Aguardamos o próximo para celebrar!</p>
            </div>
            """,
            unsafe_allow_html=True
        )
        # Mostrar contador para o próximo aniversário
        df["aniversario_ano_atual"] = df["DATA NASCIMENTO"].apply(lambda x: x.replace(year=hoje.year))
        df["dias_para_aniversario"] = (df["aniversario_ano_atual"] - hoje).dt.days
        df["dias_para_aniversario"] = df["dias_para_aniversario"].apply(lambda x: x if x >= 0 else x + 365)

        # Filtra todos os aniversariantes com a menor quantidade de dias
        proximos = df[df["dias_para_aniversario"] == df["dias_para_aniversario"].min()]
        dias = int(proximos["dias_para_aniversario"].iloc[0])
        nomes = ", ".join(proximos["NOME"])
        data = proximos["DATA NASCIMENTO"].iloc[0].strftime('%d/%m/%Y')

        st.markdown("---")
        st.markdown(
            """
            <div style="text-align: center;">
               <h3>⏳ Contador para o próximo aniversário</h3>
            </div>
            """,
            unsafe_allow_html=True
        )

        st.markdown(
            f"""
            <div style="text-align: center; font-size: 18px; margin-top: 10px;">
            🎂 <strong>Faltam {dias} dias</strong> para o aniversário de {nomes}</strong>! No dia <strong>{data}</strong>.
         </div>
          """,
           unsafe_allow_html=True
        )
