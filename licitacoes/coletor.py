#!/usr/bin/env python3
"""Robô que busca no PNCP as licitações abertas em que um MEI pode entrar.

A cada execução ele lista tudo que está recebendo proposta, abre os itens só do
que é novo ou mudou e guarda o resultado. Se o tempo acabar, continua na próxima.

Uso: python3 coletor.py PASTA [--minutos 20] [--ufs SP,RJ]
Gera PASTA/licitacoes.json (lido pelo site) e PASTA/estado.json (memória do robô).
"""
import argparse
import json
import random
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

BRASILIA = timezone(timedelta(hours=-3))
UFS = "AC AL AM AP BA CE DF ES GO MA MG MS MT PA PB PE PI PR RJ RN RO RR RS SC SE SP TO".split()
# Dispensa e credenciamento primeiro: são as mais simples para um MEI.
MODALIDADES = {"8": "Dispensa", "12": "Credenciamento", "6": "Pregão eletrônico",
               "7": "Pregão presencial", "4": "Concorrência eletrônica"}
PRIORIDADE = {m: i for i, m in enumerate(MODALIDADES)}
TAM_LISTA, TAM_ITENS, MAX_PAG_ITENS = 500, 200, 10
VERSAO = 1  # aumente quando mudar a classificação, para o robô reanalisar tudo

EXCLUSIVA_MEI, CITA_MEI, EXCLUSIVA_MEEPP = 3, 2, 1
BENEFICIO_EXCLUSIVO, BENEFICIO_COTA = 1, 3


def baixar(url, tentativas=6, espera=25):
    """O PNCP derruba conexões com frequência; por isso insistimos."""
    for n in range(tentativas):
        try:
            req = urllib.request.Request(url, headers={
                "User-Agent": "Mozilla/5.0 (buscador-licitacoes)", "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=espera) as r:
                corpo = r.read()
                return json.loads(corpo) if corpo else []
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            erro = e
        except (OSError, ValueError, EOFError) as e:
            erro = e
        except Exception as e:  # http.client.HTTPException e afins
            erro = e
        if n < tentativas - 1:
            time.sleep(min(1 + n, 5) * random.uniform(0.6, 1.4))
    raise ConnectionError(f"{url}: {erro}")


def sem_acento(t):
    t = unicodedata.normalize("NFD", t or "")
    return "".join(c for c in t if unicodedata.category(c) != "Mn").lower()


MEI = r"(?:micro ?-?empreendedor(?:es)?(?:\(?a?s?\)?)? individua(?:l|is)|\bmeis?\b)"
MEEPP = r"(?:micro ?-?empresas?\b|pequeno porte|\bepps?\b|\bme\b)"
PERTO = rf"(?:exclusiv\w*[^.;]{{0,80}}{MEI}|{MEI}[^.;]{{0,40}}exclusiv\w*)"


def nivel_pelo_texto(texto):
    """3 = diz que é exclusiva de MEI, 2 = cita MEI, 0 = não cita."""
    t = sem_acento(texto)
    if not re.search(MEI, t):
        return 0
    trecho = re.search(PERTO, t)
    if trecho:
        em_volta = t[max(0, trecho.start() - 60):trecho.end() + 80]
        negado = re.search(r"\b(?:nao|sem)\b[^.;]{0,25}exclusiv", em_volta)
        if not negado and not re.search(MEEPP, em_volta):
            return EXCLUSIVA_MEI
    return CITA_MEI


def classificar(edital, itens):
    """Devolve (nível, itens em que o MEI pode entrar); nível 0 = fora do app."""
    ativos = [i for i in itens if (i.get("situacaoCompraItem") or 1) == 1]
    so_mei = [i for i in ativos
              if nivel_pelo_texto(f"exclusiva {i.get('tipoBeneficioNome') or ''}") == EXCLUSIVA_MEI]
    if so_mei:
        return EXCLUSIVA_MEI, so_mei
    nivel = nivel_pelo_texto(edital.get("description"))
    if nivel and ativos:
        return nivel, ativos
    reservados = [i for i in ativos
                  if i.get("tipoBeneficio") in (BENEFICIO_EXCLUSIVO, BENEFICIO_COTA)]
    return (EXCLUSIVA_MEEPP, reservados) if reservados else (0, [])


def resumir(edital, nivel, itens):
    valores = [0 if i.get("orcamentoSigiloso") else (i.get("valorTotal") or 0) for i in itens]
    nomes = list(dict.fromkeys(" ".join((i.get("descricao") or "").split())[:70] for i in itens))
    return {
        "id": edital["numero_controle_pncp"],
        "n": nivel,
        "o": " ".join((edital.get("description") or "").split())[:420],
        "org": edital.get("orgao_nome") or "",
        "un": edital.get("unidade_nome") or "",
        "mun": edital.get("municipio_nome") or "",
        "uf": edital.get("uf") or "",
        "m": edital["modalidade_licitacao_id"],
        "fim": edital["data_fim_vigencia"][:16],
        "pub": (edital.get("data_publicacao_pncp") or "")[:16],
        "srp": bool(edital.get("srp")),
        "qi": len(itens),
        "v": round(sum(valores), 2),
        "vi": sorted({round(v) for v in valores if v})[:40],  # valores distintos dos itens
        "sig": sum(1 for v in valores if not v),
        "it": nomes[:8],
        "url": "https://pncp.gov.br/app/editais" + edital["item_url"].removeprefix("/compras"),
        "sis": link_seguro(edital.get("link_sistema_origem")),
    }


def link_seguro(u):
    u = (u or "").strip()
    return u if re.match(r"https?://", u) else ""


def listar(uf, achados, prazo):
    """Junta em `achados` os editais abertos da UF; se cair no meio, o que já veio fica."""
    base = ("https://pncp.gov.br/api/search/?tipos_documento=edital&ordenacao=-data"
            f"&status=recebendo_proposta&ufs={uf}&modalidades={"%7C".join(MODALIDADES)}&tam_pagina={TAM_LISTA}")
    pagina = 1
    while True:
        if time.time() > prazo:
            raise ConnectionError("tempo da listagem esgotado")
        d = baixar(f"{base}&pagina={pagina}", tentativas=15)
        if not isinstance(d, dict) or "items" not in d:
            raise ConnectionError("resposta inesperada da busca")
        achados.update((x["numero_controle_pncp"], x) for x in d["items"])
        if not d["items"] or pagina * TAM_LISTA >= d["total"]:
            return
        pagina += 1


def buscar_itens(e):
    url = (f"https://pncp.gov.br/api/pncp/v1/orgaos/{e['orgao_cnpj']}/compras/"
           f"{e['ano']}/{e['numero_sequencial']}/itens?tamanhoPagina={TAM_ITENS}")
    itens = []
    for pagina in range(1, MAX_PAG_ITENS + 1):
        lote = baixar(f"{url}&pagina={pagina}", tentativas=4) or []
        itens += lote
        if len(lote) < TAM_ITENS:
            break
    return itens


def carregar(caminho, padrao):
    try:
        return json.loads(caminho.read_text("utf-8"))
    except FileNotFoundError:
        return padrao


def gravar(caminho, dados):
    tmp = caminho.with_suffix(".tmp")
    tmp.write_text(json.dumps(dados, ensure_ascii=False, separators=(",", ":")), "utf-8")
    tmp.replace(caminho)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pasta", type=Path)
    ap.add_argument("--minutos", type=float, default=20)
    ap.add_argument("--ufs", default=",".join(UFS))
    a = ap.parse_args()
    a.pasta.mkdir(parents=True, exist_ok=True)
    inicio = time.time()
    limite = inicio + a.minutos * 60
    prazo_lista = inicio + a.minutos * 60 * 0.6
    ufs = a.ufs.split(",")

    estado = carregar(a.pasta / "estado.json", {})
    # vistos: id -> [data de atualização, uf, resumo ou None]
    vistos = estado.get("vistos", {}) if estado.get("versao") == VERSAO else {}

    abertos, falhou = {}, set()

    def tentar(uf):
        achados = {}
        try:
            listar(uf, achados, prazo_lista)
            return uf, achados, True
        except ConnectionError as e:
            print("aviso: listagem", uf, str(e)[-60:], file=sys.stderr)
            return uf, achados, False

    for rodada in (ufs, None):  # a segunda rodada repete só os estados que falharam
        with ThreadPoolExecutor(3) as ex:
            for uf, achados, completo in ex.map(tentar, rodada or sorted(falhou)):
                abertos.update(achados)
                (falhou.discard if completo else falhou.add)(uf)
    if not abertos and falhou:
        sys.exit("O PNCP não respondeu a nenhuma listagem; dados anteriores mantidos.")

    agora = datetime.now(BRASILIA).strftime("%Y-%m-%dT%H:%M")
    abertos = {k: e for k, e in abertos.items()
               if str(e.get("situacao_id")) == "1" and not e.get("cancelado")
               and (e.get("data_fim_vigencia") or "") > agora}
    # Sai o que fechou. Onde a listagem falhou, vale o que já sabíamos até o prazo vencer.
    vistos = {k: v for k, v in vistos.items()
              if k in abertos or (v[1] in falhou and (not v[2] or v[2]["fim"] > agora))}

    fila = [e for k, e in abertos.items()
            if k not in vistos or vistos[k][0] != e.get("data_atualizacao_pncp")]
    fila.sort(key=lambda e: e.get("data_publicacao_pncp") or "", reverse=True)
    fila.sort(key=lambda e: (not nivel_pelo_texto(e.get("description")),
                             PRIORIDADE.get(e["modalidade_licitacao_id"], 9)))
    print(f"{len(abertos)} abertas, {len(fila)} para analisar, {len(falhou)} listagens falharam "
          f"({time.time() - inicio:.0f}s)")

    erros = 0

    def analisar(e):
        if time.time() > limite:
            return e, "tempo"
        try:
            return e, buscar_itens(e)
        except ConnectionError:
            return e, None

    pendentes = 0
    with ThreadPoolExecutor(4) as ex:
        for e, itens in ex.map(analisar, fila):
            if itens == "tempo":
                pendentes += 1
            elif itens is None:
                erros += 1
                pendentes += 1
            else:
                nivel, uteis = classificar(e, itens)
                vistos[e["numero_controle_pncp"]] = [
                    e.get("data_atualizacao_pncp"), e.get("uf"),
                    resumir(e, nivel, uteis) if nivel else None]

    lista = sorted((v[2] for v in vistos.values() if v[2]), key=lambda x: x["pub"], reverse=True)
    gravar(a.pasta / "estado.json", {"versao": VERSAO, "vistos": vistos})
    gravar(a.pasta / "licitacoes.json", {
        "atualizado": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "abertas": len(abertos), "pendentes": pendentes,
        "ufs_com_falha": sorted(falhou), "licitacoes": lista})
    por_nivel = {n: sum(x["n"] == n for x in lista) for n in (3, 2, 1)}
    print(f"{len(lista)} servem para MEI (exclusiva MEI: {por_nivel[3]}, cita MEI: {por_nivel[2]}, "
          f"ME/EPP: {por_nivel[1]}); pendentes {pendentes}, erros {erros}; {time.time() - inicio:.0f}s")


if __name__ == "__main__":
    main()
