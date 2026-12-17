"""Executa SQL não confiável num processo separado, com timeout que mata o processo.

Camadas: política de AST (politica.py) -> DuckDB só leitura, sem acesso externo, sem extensões
automáticas, configuração travada, memória e linhas limitadas -> processo filho que morre no timeout.
"""

import multiprocessing as mp
from collections.abc import Collection
from dataclasses import dataclass, field
from multiprocessing.connection import Connection
from pathlib import Path

from .politica import ConsultaProibida, validar


@dataclass(frozen=True)
class Resultado:
    ok: bool
    linhas: list[tuple] = field(default_factory=list)
    erro: str = ""


def conectar(caminho: str, memoria: str = "1GB"):  # noqa: ANN201 - duckdb importado só no processo filho
    import duckdb

    return duckdb.connect(
        caminho,
        read_only=True,
        config={
            "enable_external_access": False,
            "autoinstall_known_extensions": False,
            "autoload_known_extensions": False,
            "memory_limit": memoria,
            "threads": 2,
            "lock_configuration": True,
        },
    )


def _trabalhador(caminho: str, memoria: str, max_linhas: int, canal: Connection) -> None:
    con = conectar(caminho, memoria)
    while True:
        sql = canal.recv()
        if sql is None:
            return
        try:
            linhas = con.execute(sql).fetchmany(max_linhas + 1)
            canal.send(Resultado(False, erro="linhas demais") if len(linhas) > max_linhas else Resultado(True, linhas))
        except Exception as erro:  # noqa: BLE001 - qualquer erro do banco vira resultado, nunca derruba o trabalho
            canal.send(Resultado(False, erro=f"erro: {type(erro).__name__}: {str(erro)[:300]}"))


class Executor:
    def __init__(
        self,
        banco: Path | str,
        tabelas: Collection[str],
        timeout_s: float = 5.0,
        max_linhas: int = 10_000,
        memoria: str = "1GB",
    ) -> None:
        self.banco, self.tabelas = str(banco), set(tabelas)
        self.timeout_s, self.max_linhas, self.memoria = timeout_s, max_linhas, memoria
        self._ctx = mp.get_context("spawn")
        self._processo: mp.process.BaseProcess | None = None
        self._canal: Connection | None = None

    def _iniciar(self) -> None:
        self._canal, filho = self._ctx.Pipe()
        self._processo = self._ctx.Process(
            target=_trabalhador, args=(self.banco, self.memoria, self.max_linhas, filho), daemon=True
        )
        self._processo.start()

    def _matar(self) -> None:
        if self._processo is not None:
            self._processo.kill()
            self._processo.join()
        self._processo = self._canal = None

    def executar(self, sql: str) -> Resultado:
        try:
            sql = validar(sql, self.tabelas)
        except ConsultaProibida as erro:
            return Resultado(False, erro=f"proibida: {erro}")
        if self._processo is None or not self._processo.is_alive():
            self._iniciar()
        assert self._canal is not None
        self._canal.send(sql)
        if not self._canal.poll(self.timeout_s):
            self._matar()  # o próximo executar() sobe um processo novo
            return Resultado(False, erro="timeout")
        return self._canal.recv()

    def fechar(self) -> None:
        if self._processo is not None and self._processo.is_alive() and self._canal is not None:
            self._canal.send(None)
            self._processo.join(timeout=2)
        self._matar()

    def __enter__(self) -> "Executor":
        return self

    def __exit__(self, *_: object) -> None:
        self.fechar()
