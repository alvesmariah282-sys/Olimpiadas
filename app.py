"""
Organizador das Olimpíadas - classes do programa.

    Aluno       -> dados de UMA pessoa (nome, turma, número, telefone, esportes...)
    Equipe      -> lista de alunos de um esporte + categoria + gênero
    Campeonato  -> lê a planilha, cria os alunos, monta as equipes e verifica problemas

Regra de ouro do projeto:
    dado de uma pessoa fica no Aluno, lista de um esporte fica na Equipe,
    e regra que envolve todo mundo (duplicados, por exemplo) fica no Campeonato.
"""
import re
import unicodedata
from collections import defaultdict

import pandas as pd

GENEROS = ("Feminino", "Masculino")

# Marcações aceitas como "inscrito" (comparadas sem acento e em minúsculas)
MARCAS_INSCRICAO = {"x", "sim", "s", "1", "v", "✓", "✔"}
# Marcações que significam "não inscrito" (não geram alerta)
MARCAS_VAZIAS = {"0", "nao", "n", "-", "--"}

# Nomes de coluna (sem acento, minúsculos) que o programa reconhece
COL_NOME = {"nome", "aluno", "nome do aluno"}
COL_TURMA = {"turma"}
COL_NUMERO = {"numero", "num", "n", "no"}
COL_TELEFONE = {"telefone", "tel", "celular", "fone", "contato"}
# Se alguma destas palavras aparecer no título, a coluna NÃO é esporte
PALAVRAS_IGNORADAS = {"resp", "responsavel", "obs", "observacao", "observacoes",
                      "email", "nasc", "nascimento", "cpf", "rg"}

COLUNAS_PROBLEMAS = ["Tipo", "Aluno", "Categoria", "Gênero", "Turma", "Aba", "Linha", "Detalhe"]


# ------------------------------------------------------------------ utilidades
def sem_acento(texto):
    decomposto = unicodedata.normalize("NFKD", str(texto))
    return "".join(c for c in decomposto if not unicodedata.combining(c))


def chave(texto):
    """Versão 'comparável' de um texto: sem acento, minúsculo, espaços normalizados."""
    return re.sub(r"\s+", " ", sem_acento(texto)).strip().lower()


def limpar(valor):
    """Converte qualquer valor lido da planilha em texto limpo ('' se estiver vazio)."""
    if valor is None:
        return ""
    texto = str(valor).strip()
    if texto.lower() in ("nan", "none", "nat"):
        return ""
    if re.fullmatch(r"\d+\.0", texto):  # 2198190945.0 -> 2198190945
        texto = texto[:-2]
    return texto


def rotulo_categoria(numero):
    return f"{numero}ª Categoria"


def formatar_esporte(titulo):
    """'HANDEBOL' -> 'Handebol', mas mantém siglas e códigos: 'TDM', 'FUT7'."""
    t = " ".join(titulo.split())
    if len(t) <= 4 or any(c.isdigit() for c in t):
        return t.upper()
    return t[:1].upper() + t[1:].lower()


def interpretar_nome_da_aba(nome_aba):
    """'2ª Cat Fem' -> (2, 'Feminino'). Devolve None se a aba não seguir o modelo."""
    k = chave(nome_aba)
    achou = re.search(r"(\d+)\s*[ao]?\s*cat", k)
    if not achou:
        return None
    if "fem" in k:
        genero = "Feminino"
    elif "masc" in k:
        genero = "Masculino"
    else:
        return None
    return int(achou.group(1)), genero


# ------------------------------------------------------------------ Aluno
class Aluno:
    """Uma pessoa inscrita nas olimpíadas."""

    def __init__(self, nome, turma, numero, telefone, categoria, genero, aba="", linha=None):
        self.nome = nome
        self.turma = turma
        self.numero = numero
        self.telefone = telefone
        self.categoria = categoria      # número da categoria (1, 2, 3, 4...)
        self.genero = genero            # "Feminino" ou "Masculino"
        self.esportes = []              # esportes em que se inscreveu
        self.marcacoes_invalidas = []   # [(esporte, texto)] marcações que não deu para entender
        self.aba = aba                  # de onde veio (para achar o erro na planilha)
        self.linha = linha

    def inscrever(self, esporte):
        if esporte not in self.esportes:
            self.esportes.append(esporte)

    def total_de_esportes(self):
        return len(self.esportes)

    def campos_faltando(self):
        faltando = []
        if not self.nome:
            faltando.append("nome")
        if not self.numero:
            faltando.append("número")
        if not self.telefone:
            faltando.append("telefone")
        return faltando

    def dados_completos(self):
        return not self.campos_faltando()

    @property
    def telefone_digitos(self):
        return re.sub(r"\D", "", self.telefone)

    def telefone_valido(self):
        """Aceita DDD + número (10 ou 11 dígitos), com ou sem o 55 na frente."""
        d = self.telefone_digitos
        if len(d) in (12, 13) and d.startswith("55"):
            d = d[2:]
        return len(d) in (10, 11)

    def chave_nome(self):
        return chave(self.nome)

    def __repr__(self):
        return f"Aluno({self.nome!r}, {rotulo_categoria(self.categoria)}, {self.genero})"


# ------------------------------------------------------------------ Equipe
class Equipe:
    """Grupo de alunos de um esporte numa categoria e gênero. Ex.: Basquete, 1ª Cat, Feminino."""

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
        """Lista (em ordem alfabética) com os dados que vão para a lista final."""
        ordenados = sorted(self.alunos, key=lambda a: a.chave_nome())
        return [{"Nome": a.nome, "Turma": a.turma, "Número": a.numero, "Telefone": a.telefone}
                for a in ordenados]

    def __repr__(self):
        return f"Equipe({self.esporte} - {rotulo_categoria(self.categoria)} - {self.genero}: {self.quantidade()})"


# ------------------------------------------------------------------ Campeonato
class Campeonato:
    """Coordena tudo: lê a planilha, monta as equipes e procura problemas."""

    def __init__(self):
        self.alunos = []
        self.equipes = {}                 # (esporte, categoria, genero) -> Equipe
        self.abas_lidas = []              # [(nome da aba, categoria, genero, [esportes])]
        self.abas_ignoradas = []          # [(nome da aba, motivo)]
        self._nomes_esportes = {}         # chave do cabeçalho -> nome bonito

    @classmethod
    def de_planilha(cls, arquivo):
        """Atalho: lê a planilha e já gera as equipes."""
        campeonato = cls()
        campeonato.carregar_planilha(arquivo)
        campeonato.gerar_equipes()
        return campeonato

    # ---------- leitura
    def carregar_planilha(self, arquivo):
        """Lê todas as abas do Excel. 'arquivo' pode ser um caminho ou um arquivo aberto."""
        abas = pd.read_excel(arquivo, sheet_name=None, header=None, dtype=str)
        for nome_aba, tabela in abas.items():
            self._ler_aba(nome_aba, tabela)

    def _nome_esporte(self, titulo):
        k = chave(titulo)
        if k not in self._nomes_esportes:
            self._nomes_esportes[k] = formatar_esporte(titulo)
        return self._nomes_esportes[k]

    def _ler_aba(self, nome_aba, tabela):
        info = interpretar_nome_da_aba(nome_aba)
        if info is None:
            self.abas_ignoradas.append((nome_aba, "o nome não indica categoria e gênero (ex.: '2ª Cat Fem')"))
            return
        categoria, genero = info

        tabela = tabela.dropna(how="all").dropna(axis=1, how="all")
        linha_cabecalho = None
        for idx, linha in tabela.head(15).iterrows():
            if any(chave(limpar(v)) in COL_NOME for v in linha):
                linha_cabecalho = idx
                break
        if linha_cabecalho is None:
            self.abas_ignoradas.append((nome_aba, "não achei a coluna NOME"))
            return

        # Descobre o papel de cada coluna a partir do cabeçalho
        col_nome = col_turma = col_numero = col_tel = None
        col_esportes = {}  # coluna -> nome do esporte
        for col in tabela.columns:
            titulo = limpar(tabela.loc[linha_cabecalho, col])
            k = chave(titulo)
            if not k:
                continue
            palavras = set(re.findall(r"[a-z0-9]+", k))
            if k in COL_NOME:
                col_nome = col
            elif palavras & PALAVRAS_IGNORADAS:
                continue
            elif k in COL_TURMA:
                col_turma = col
            elif k in COL_NUMERO:
                col_numero = col
            elif k in COL_TELEFONE:
                col_tel = col
            else:
                col_esportes[col] = self._nome_esporte(titulo)

        def valor(linha, col):
            return limpar(linha[col]) if col is not None else ""

        for idx, linha in tabela.loc[tabela.index > linha_cabecalho].iterrows():
            aluno = Aluno(valor(linha, col_nome), valor(linha, col_turma), valor(linha, col_numero),
                          valor(linha, col_tel), categoria, genero, aba=nome_aba, linha=int(idx) + 1)
            for col, esporte in col_esportes.items():
                marca = limpar(linha[col])
                if not marca:
                    continue
                k = chave(marca)
                if k in MARCAS_INSCRICAO:
                    aluno.inscrever(esporte)
                elif k not in MARCAS_VAZIAS:
                    aluno.marcacoes_invalidas.append((esporte, marca))
            linha_vazia = not (aluno.nome or aluno.turma or aluno.numero or aluno.telefone
                               or aluno.esportes or aluno.marcacoes_invalidas)
            if not linha_vazia:
                self.alunos.append(aluno)

        self.abas_lidas.append((nome_aba, categoria, genero, list(col_esportes.values())))

    # ---------- equipes
    def gerar_equipes(self):
        """Cria uma Equipe para cada (esporte, categoria, gênero) com a lista de alunos inscritos."""
        self.equipes = {}
        for aluno in self.alunos:
            for esporte in aluno.esportes:
                k = (esporte, aluno.categoria, aluno.genero)
                if k not in self.equipes:
                    self.equipes[k] = Equipe(*k)
                self.equipes[k].adicionar_aluno(aluno)

    def esportes(self):
        return sorted({e for (e, _, _) in self.equipes})

    def categorias(self, esporte=None):
        return sorted({c for (e, c, _) in self.equipes if esporte is None or e == esporte})

    def quantidade(self, esporte, categoria, genero):
        equipe = self.equipes.get((esporte, categoria, genero))
        return equipe.quantidade() if equipe else 0

    def resumo_texto(self, esporte, categoria):
        """Ex.: '17 alunas e 13 alunos'."""
        f = self.quantidade(esporte, categoria, "Feminino")
        m = self.quantidade(esporte, categoria, "Masculino")
        return (f"{f} aluna{'' if f == 1 else 's'} e "
                f"{m} aluno{'' if m == 1 else 's'}")

    def lista_por_esporte(self, esporte, categoria):
        """Lista final do esporte/categoria: feminino primeiro e masculino embaixo."""
        linhas = []
        for genero in GENEROS:
            equipe = self.equipes.get((esporte, categoria, genero))
            if equipe:
                for dados in equipe.listar_alunos():
                    linhas.append({"Gênero": genero, **dados})
        return pd.DataFrame(linhas, columns=["Gênero", "Nome", "Turma", "Número", "Telefone"])

    def alunos_por_esporte(self):
        """Tabela com a quantidade de alunos de cada equipe."""
        linhas = [{"Esporte": e.esporte, "Categoria": rotulo_categoria(e.categoria),
                   "Gênero": e.genero, "Alunos": e.quantidade()}
                  for e in self.equipes.values()]
        tabela = pd.DataFrame(linhas, columns=["Esporte", "Categoria", "Gênero", "Alunos"])
        return tabela.sort_values(["Esporte", "Categoria", "Gênero"]).reset_index(drop=True)

    # ---------- verificação
    def verificar_problemas(self, max_esportes=4):
        """Procura erros e dados faltando. Devolve uma tabela pronta para exibir."""
        linhas = []

        def registrar(tipo, aluno, detalhe):
            linhas.append({"Tipo": tipo, "Aluno": aluno.nome or "(sem nome)",
                           "Categoria": rotulo_categoria(aluno.categoria), "Gênero": aluno.genero,
                           "Turma": aluno.turma, "Aba": aluno.aba, "Linha": aluno.linha,
                           "Detalhe": detalhe})

        # 1) problemas de cada aluno isoladamente
        for a in self.alunos:
            if not a.nome:
                registrar("Nome em branco", a, "Linha com dados, mas sem o nome do aluno.")
            if not a.telefone:
                registrar("Sem telefone", a, "Telefone não preenchido.")
            elif not a.telefone_valido():
                registrar("Telefone inválido", a,
                          f"'{a.telefone}' não parece ter DDD + número (10 ou 11 dígitos).")
            if not a.numero:
                registrar("Sem número", a, "Número não preenchido.")
            if a.total_de_esportes() == 0:
                registrar("Sem esporte", a, "Não marcou nenhum esporte.")
            elif a.total_de_esportes() > max_esportes:
                registrar("Muitos esportes", a,
                          f"Inscrito em {a.total_de_esportes()} esportes: {', '.join(a.esportes)}.")
            for esporte, texto in a.marcacoes_invalidas:
                registrar("Marcação não reconhecida", a,
                          f"Em {esporte} está '{texto}' (não contei como inscrição).")

        # 2) problemas que comparam vários alunos (por isso ficam no Campeonato)
        por_nome = defaultdict(list)
        for a in self.alunos:
            if a.nome:
                por_nome[a.chave_nome()].append(a)
        for grupo in por_nome.values():
            if len(grupo) > 1:
                for a in grupo:
                    outros = [o for o in grupo if o is not a]
                    onde = "; ".join(f"{o.aba}, linha {o.linha}, turma {o.turma or '?'}" for o in outros)
                    registrar("Aluno duplicado", a, f"Mesmo nome também em: {onde}.")

        por_telefone = defaultdict(list)
        for a in self.alunos:
            if a.telefone_digitos:
                por_telefone[a.telefone_digitos].append(a)
        for grupo in por_telefone.values():
            if len({a.chave_nome() for a in grupo}) > 1:
                for a in grupo:
                    outros = [o.nome or "(sem nome)" for o in grupo if o is not a]
                    registrar("Telefone repetido", a,
                              f"Mesmo telefone de: {', '.join(outros)} (pode ser telefone deslocado).")

        tabela = pd.DataFrame(linhas, columns=COLUNAS_PROBLEMAS)
        return tabela.sort_values(["Tipo", "Aba", "Linha"]).reset_index(drop=True)
