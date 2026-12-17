"""Baixa os microdados do Censo Escolar 2025 (INEP) e a população municipal (IBGE) para dados/bruto/.

Uso: uv run python dados/baixar.py
Fontes: https://www.gov.br/inep/pt-br/acesso-a-informacao/dados-abertos/microdados/censo-escolar
        https://apisidra.ibge.gov.br (tabela 6579, estimativa de população)
"""

import hashlib
import json
import re
import shutil
import subprocess
import zipfile
from pathlib import Path

URL_ZIP = "https://download.inep.gov.br/dados_abertos/microdados_censo_escolar_2025_.zip"  # o "_" final faz parte
URL_POPULACAO = "https://apisidra.ibge.gov.br/values/t/6579/n6/all/v/9324/p/2025"
TABELAS = ("Tabela_Escola", "Tabela_Matricula", "Tabela_Docente", "Tabela_Turma")
DESTINO = Path(__file__).parent / "bruto" / "censo_2025"


def _md5(caminho: Path) -> str:
    h = hashlib.md5()  # noqa: S324 - só para conferir com o md5 publicado pelo INEP
    with caminho.open("rb") as f:
        for bloco in iter(lambda: f.read(1 << 20), b""):
            h.update(bloco)
    return h.hexdigest()


def _baixar(url: str, alvo: Path) -> None:
    """curl em vez de urllib: o servidor do INEP manda a cadeia de certificados incompleta (o curl do Windows
    completa pelo repositório do sistema) e derruba conexões longas (-C - retoma de onde parou)."""
    if alvo.exists():
        return
    parcial = alvo.with_suffix(".parcial")
    subprocess.run(
        ["curl", "-fL", "--retry", "30", "--retry-all-errors", "-C", "-", "-o", str(parcial), url], check=True
    )
    parcial.replace(alvo)


def baixar_censo() -> None:
    DESTINO.mkdir(parents=True, exist_ok=True)
    faltando = [t for t in TABELAS if not list(DESTINO.glob(f"{t}_2025*.csv"))]
    if not faltando:
        return
    arquivo_zip = DESTINO.parent / "microdados_censo_escolar_2025.zip"
    _baixar(URL_ZIP, arquivo_zip)
    with zipfile.ZipFile(arquivo_zip) as z:
        md5s = {}
        for nome in z.namelist():
            if nome.lower().endswith(".txt") and "md5" in nome.lower():
                for linha in z.read(nome).decode("latin-1").splitlines():
                    partes = linha.split()
                    if len(partes) >= 2:
                        md5s[Path(partes[-1].lstrip("*")).name] = partes[0].lower()
        for nome in z.namelist():
            base = Path(nome).name
            if any(base.startswith(t) for t in faltando) and base.lower().endswith(".csv"):
                alvo = DESTINO / base
                with z.open(nome) as origem, alvo.open("wb") as saida:
                    shutil.copyfileobj(origem, saida)
                esperado = md5s.get(base)
                if esperado and _md5(alvo) != esperado:
                    raise RuntimeError(f"md5 não confere: {base}")
                print(f"extraído {base}" + (" (md5 ok)" if esperado else ""))


def baixar_populacao() -> None:
    alvo = DESTINO / "populacao_municipios_2025.json"
    if alvo.exists():
        return
    bruto = DESTINO / "sidra_6579.json"
    _baixar(URL_POPULACAO, bruto)
    linhas = json.loads(bruto.read_text(encoding="utf-8"))[1:]  # a primeira linha é o cabeçalho
    populacao = {int(x["D1C"]): int(x["V"]) for x in linhas if re.fullmatch(r"\d+", x.get("V", ""))}
    alvo.write_text(json.dumps(populacao), encoding="utf-8")
    print(f"população de {len(populacao)} municípios")


if __name__ == "__main__":
    baixar_censo()
    baixar_populacao()
