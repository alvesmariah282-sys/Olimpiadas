"""
Organizador das Olimpíadas
===========================

Programa que lê a planilha das olimpíadas escolares, gera as listas
por esporte/categoria e avisa onde há erro ou dado faltando.

Como rodar:
    pip install streamlit pandas openpyxl
    streamlit run app.py

A ideia principal, em uma frase:
    dado de uma pessoa fica no Aluno, lista de um esporte fica na
    Equipe, e regra que envolve todo mundo fica no Campeonato.
"""

import re
import unicodedata

import pandas as pd
import streamlit as st


# ----------------------------------------------------------------------
# Classe Aluno: guarda os dados de UMA pessoa
# ----------------------------------------------------------------------
class Aluno:
    def __init__(self, nome, turma, numero, telefone, categoria, genero):
        self.nome = nome
        self.turma = turma
        self.numero = numero
        self.telefone = telefone
        self.categoria = categoria
        self.genero = genero
        self.esportes = []  # lista de esportes em que ele se inscreveu

    def inscrever(self, esporte):
        """Inscreve o aluno num esporte, sem repetir."""
        if esporte not in self.esportes:
            self.esportes.append(esporte)

    def total_de_esportes(self):
        return len(self.esportes)

    def dados_faltando(self):
        """Devolve a lista de campos importantes que estão vazios."""
        faltando = []
        if not self.nome:
            faltando.append("nome")
        if not self.turma:
            faltando.append("turma")
        if not self.numero:
            faltando.append("número")
        if not self.telefone:
            faltando.append("telefone")
        return faltando


# ----------------------------------------------------------------------
# Classe Equipe: um grupo concreto, ex. "Basquete, 1ª Cat, Feminino"
# ----------------------------------------------------------------------
class Equipe:
    def __init__(self, esporte, categoria, genero):
        self.esporte = esporte
        self.categoria = categoria
        self.genero = genero
        self.alunos = []

    def adicionar_aluno(self, aluno):
        if aluno not in self.alunos:
            self.alunos.append(aluno)

    def quantidade(self):
        return len(self.alunos)

    def listar_alunos(self):
        """Devolve os alunos como lista de dicionários, pronta pra tabela."""
        return [
            {
                "NOME": aluno.nome,
                "TURMA": aluno.turma,
                "NÚMERO": aluno.numero,
                "TELEFONE": aluno.telefone,
            }
            for aluno in self.alunos
        ]


# ----------------------------------------------------------------------
# Classe Campeonato: coordena tudo
# Lê a planilha, cria os Alunos, monta as Equipes e verifica problemas.
# ----------------------------------------------------------------------
class Campeonato:
    # Colunas que NÃO são esporte. Todo o resto da planilha é esporte.
    # Os nomes aqui estão sem acento porque a comparação ignora
    # acento e maiúscula/minúscula: "Número", "NUMERO" e "número"
    # são tratados como a mesma coluna.
    COLUNAS_FIXAS = {"NOME", "TURMA", "NUMERO", "TELEFONE"}

    def __init__(self):
        self.alunos = []
        self.equipes = {}  # chave: (esporte, categoria, gênero) -> Equipe

    # ---------- leitura da planilha ----------
    def carregar(self, abas):
        """
        Recebe as abas já lidas pelo Pandas:
            abas = {"1ª Cat Fem": tabela, "1ª Cat Masc": tabela, ...}
        Para cada linha da planilha, cria um objeto Aluno e inscreve
        esse aluno nos esportes em que a célula tem "X".
        """
        for nome_da_aba, tabela in abas.items():
            categoria, genero = self._categoria_e_genero(nome_da_aba)
            esportes_da_aba = self._esportes_da_aba(tabela)

            # Ignora abas que não são de inscrição, como as abas de
            # lista por esporte ("Basquete - 1ª Cat"), que só têm
            # NOME, TURMA, NÚMERO e TELEFONE, sem coluna de esporte.
            # Sem isso, os mesmos alunos seriam lidos de novo, duplicados.
            if not esportes_da_aba:
                continue
            # Mapa do nome "arrumado" da coluna para o nome original
            # dela na planilha. Assim "Nome", "NOME" e "nome" funcionam.
            colunas = {
                self._normalizar(coluna): coluna for coluna in tabela.columns
            }

            def celula(linha, nome):
                coluna = colunas.get(nome)
                return linha.get(coluna) if coluna is not None else None

            for _, linha in tabela.iterrows():
                aluno = Aluno(
                    nome=self._texto(celula(linha, "NOME")),
                    turma=self._texto(celula(linha, "TURMA")),
                    numero=self._texto(celula(linha, "NUMERO")),
                    telefone=self._texto(celula(linha, "TELEFONE")),
                    categoria=categoria,
                    genero=genero,
                )

                # Inscreve o aluno onde tiver X (ou "sim", ou 1).
                for esporte, coluna_original in esportes_da_aba:
                    if self._eh_inscricao(linha.get(coluna_original)):
                        aluno.inscrever(esporte)

                self.alunos.append(aluno)

        self.gerar_equipes()

    def gerar_equipes(self):
        """Monta uma Equipe para cada combinação esporte + categoria + gênero."""
        self.equipes = {}
        for aluno in self.alunos:
            for esporte in aluno.esportes:
                chave = (esporte, aluno.categoria, aluno.genero)
                if chave not in self.equipes:
                    self.equipes[chave] = Equipe(esporte, aluno.categoria, aluno.genero)
                self.equipes[chave].adicionar_aluno(aluno)

    # ---------- verificações ----------
    def verificar_problemas(self):
        """Procura erros comuns e devolve uma lista de avisos em texto."""
        problemas = []

        # Aluno duplicado: mesmo nome, na mesma categoria e gênero.
        vistos = {}
        for aluno in self.alunos:
            chave = (aluno.nome.lower(), aluno.categoria, aluno.genero)
            if aluno.nome and chave in vistos:
                problemas.append(
                    f"Aluno duplicado: {aluno.nome} "
                    f"({aluno.categoria}, {aluno.genero}) aparece mais de uma vez."
                )
            vistos[chave] = aluno

        for aluno in self.alunos:
            faltando = aluno.dados_faltando()
            if faltando:
                problemas.append(
                    f"{aluno.nome or '(sem nome)'} "
                    f"({aluno.categoria}, {aluno.genero}) está sem: "
                    + ", ".join(faltando)
                    + "."
                )
            if aluno.total_de_esportes() == 0:
                problemas.append(
                    f"{aluno.nome} ({aluno.categoria}, {aluno.genero}) "
                    "não marcou nenhum esporte."
                )
            if aluno.total_de_esportes() >= 4:
                problemas.append(
                    f"{aluno.nome} ({aluno.categoria}, {aluno.genero}) "
                    f"está inscrito em {aluno.total_de_esportes()} esportes. "
                    "Vale conferir se é isso mesmo."
                )

        return problemas

    # ---------- consultas usadas pela tela ----------
    def esportes(self):
        return sorted({esporte for esporte, _, _ in self.equipes})

    def categorias(self):
        return sorted({categoria for _, categoria, _ in self.equipes})

    def generos(self):
        return sorted({genero for _, _, genero in self.equipes})

    def buscar_equipe(self, esporte, categoria, genero):
        return self.equipes.get((esporte, categoria, genero))

    def alunos_por_esporte(self):
        """Conta quantos alunos há em cada esporte, somando tudo."""
        contagem = {}
        for (esporte, _, _), equipe in self.equipes.items():
            contagem[esporte] = contagem.get(esporte, 0) + equipe.quantidade()
        return contagem

    # ---------- ajudantes internos ----------
    def _esportes_da_aba(self, tabela):
        """
        Descobre os esportes pelo cabeçalho da planilha.
        Não escrevemos os nomes dos esportes no código: se outra
        olimpíada tiver natação, o programa descobre sozinho.
        """
        esportes = []
        for coluna in tabela.columns:
            nome = self._normalizar(coluna)
            if nome in self.COLUNAS_FIXAS:
                continue
            if "RESP" in nome:  # ex.: TELEFONE DO RESPONSÁVEL
                continue
            # Guarda o nome de exibição (em maiúsculas, como na
            # planilha de exemplo) e o nome original da coluna,
            # que é o que serve para ler a célula da linha.
            esportes.append((str(coluna).strip().upper(), coluna))
        return esportes

    @staticmethod
    def _normalizar(nome):
        """'Número' -> 'NUMERO'; ' telefone ' -> 'TELEFONE'."""
        texto = unicodedata.normalize("NFKD", str(nome).strip())
        sem_acento = "".join(c for c in texto if not unicodedata.combining(c))
        return sem_acento.upper()

    def _categoria_e_genero(self, nome_da_aba):
        """Ex.: '2ª Cat Fem' -> ('2ª Cat', 'Feminino')."""
        texto = str(nome_da_aba).strip()
        genero = "—"
        if re.search(r"\bfem", texto, re.IGNORECASE):
            genero = "Feminino"
        elif re.search(r"\bmasc", texto, re.IGNORECASE):
            genero = "Masculino"

        # Tira a palavra do gênero e o que vem depois de "-" (ex.: "- 25").
        categoria = re.sub(r"\b(fem|masc|feminino|masculino)\b.*", "", texto, flags=re.I)
        categoria = categoria.split("-")[0].strip()
        return categoria or texto, genero

    @staticmethod
    def _eh_inscricao(valor):
        """Entende X, x, sim e 1 como inscrição."""
        if valor is None:
            return False
        return str(valor).strip().lower() in {"x", "sim", "s", "1", "1.0"}

    @staticmethod
    def _texto(valor):
        """Transforma a célula em texto limpo; célula vazia vira ''."""
        if valor is None or (isinstance(valor, float) and pd.isna(valor)):
            return ""
        texto = str(valor).strip()
        # Número lido como 21999990001.0 vira 21999990001
        if texto.endswith(".0") and texto[:-2].isdigit():
            texto = texto[:-2]
        return "" if texto.lower() == "nan" else texto


# ----------------------------------------------------------------------
# Tela do Streamlit
# O Streamlit é só a tela: quem lê a planilha é o Pandas, e quem
# organiza os dados são as classes acima.
# ----------------------------------------------------------------------
def converter_link_da_planilha(link):
    """
    Transforma um link do Google Planilhas num link de download .xlsx.

    O link que a pessoa copia do navegador é para abrir a planilha
    na tela, não para baixar o arquivo. O Pandas precisa do arquivo,
    então trocamos o final do link por /export?format=xlsx.

    Se o link já for de um arquivo .xlsx direto, devolve ele mesmo.
    """
    link = link.strip()
    padrao_google = re.search(r"docs\.google\.com/spreadsheets/d/([^/]+)", link)
    if padrao_google:
        codigo_da_planilha = padrao_google.group(1)
        return (
            f"https://docs.google.com/spreadsheets/d/{codigo_da_planilha}"
            "/export?format=xlsx"
        )
    return link


def main():
    st.title("🏆 Olimpíadas — Organizador de Equipes")
    st.write(
        "Envie a planilha das olimpíadas e o programa gera as listas "
        "por esporte e categoria, e avisa onde há erro ou dado faltando."
    )

    st.warning("⚠️ Colocar apenas os arquivos com as categorias")

    # A pessoa pode enviar o arquivo ou colar o link da planilha.
    opcao = st.radio(
        "Como você quer enviar a planilha?",
        ["Enviar arquivo", "Colar link da planilha"],
        horizontal=True,
    )

    if opcao == "Enviar arquivo":
        fonte = st.file_uploader("Envie a planilha das olimpíadas", type=["xlsx"])
        if fonte is None:
            st.info("Envie uma planilha .xlsx para começar.")
            return
    else:
        link = st.text_input(
            "Cole o link da planilha",
            placeholder="https://docs.google.com/spreadsheets/d/...",
        )
        st.info(
            "📋 **Vai usar um link do Google Planilhas?**\n\n"
            "Antes de colar o link aqui, confira o compartilhamento da planilha:\n\n"
            "1. Abra a planilha no Google Planilhas.\n"
            "2. Clique em **Compartilhar**, no canto superior direito.\n"
            "3. Em **Acesso geral**, troque de “Restrito” para "
            "“Qualquer pessoa com o link”.\n"
            "4. Deixe como **Leitor** e clique em **Copiar link**.\n"
            "5. Cole o link copiado no campo acima.\n\n"
            "Se a planilha estiver privada, o programa não consegue ler "
            "os dados. Também funciona colar o link direto de um arquivo .xlsx."
        )
        if not link.strip():
            st.info("Cole o link da planilha para começar.")
            return
        fonte = converter_link_da_planilha(link)

    # O Pandas lê TODAS as abas de uma vez com sheet_name=None.
    # O resultado é um dicionário: nome da aba -> tabela daquela aba.
    # Ele lê tanto um arquivo enviado quanto um link.
    try:
        abas = pd.read_excel(fonte, sheet_name=None, dtype=str)
    except Exception as erro:
        st.error(
            "Não consegui ler essa planilha. Confira se o arquivo é .xlsx "
            "ou, se for link do Google Planilhas, se o compartilhamento está "
            "como “qualquer pessoa com o link pode ver”."
        )
        with st.expander("Detalhes do erro (para depuração)"):
            st.code(str(erro))
        return

    campeonato = Campeonato()
    campeonato.carregar(abas)

    # Números gerais
    col1, col2, col3 = st.columns(3)
    col1.metric("Alunos", len(campeonato.alunos))
    col2.metric("Equipes", len(campeonato.equipes))
    problemas = campeonato.verificar_problemas()
    col3.metric("Alertas", len(problemas))

    # Filtros
    st.subheader("Lista por esporte")
    col1, col2, col3 = st.columns(3)
    categoria = col1.selectbox("Categoria", campeonato.categorias())
    genero = col2.selectbox("Gênero", campeonato.generos())
    esporte = col3.selectbox("Esporte", campeonato.esportes())

    equipe = campeonato.buscar_equipe(esporte, categoria, genero)
    if equipe is None or equipe.quantidade() == 0:
        st.info("Nenhum aluno nessa combinação de esporte, categoria e gênero.")
    else:
        st.write(
            f"**{esporte.title()} — {categoria} — {genero}: "
            f"{equipe.quantidade()} aluno(s)**"
        )
        tabela = pd.DataFrame(equipe.listar_alunos())
        st.dataframe(tabela, use_container_width=True)
        st.download_button(
            "Baixar esta lista (CSV)",
            data=tabela.to_csv(index=False).encode("utf-8"),
            file_name=f"{esporte.lower()}-{categoria}-{genero}.csv",
            mime="text/csv",
        )

    # Gráfico de alunos por esporte
    st.subheader("Alunos por esporte")
    contagem = campeonato.alunos_por_esporte()
    if contagem:
        grafico = pd.DataFrame(
            {"Alunos": list(contagem.values())}, index=list(contagem.keys())
        )
        st.bar_chart(grafico)

    # Alertas de erro
    st.subheader("Alertas para conferir")
    if not problemas:
        st.success("Nenhum problema encontrado na planilha. 🎉")
    else:
        for problema in problemas:
            st.warning(problema)


if __name__ == "__main__":
    main()
