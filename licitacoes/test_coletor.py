import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import coletor
from coletor import classificar, link_seguro, nivel_pelo_texto


def item(b, nome="", situacao=1):
    return {"tipoBeneficio": b, "tipoBeneficioNome": nome, "situacaoCompraItem": situacao}


class Classificacao(unittest.TestCase):
    def test_texto(self):
        casos = {
            "Contratação exclusiva para MEI de serviços de pintura": 3,
            "Destinado exclusivamente à participação de Microempreendedores Individuais": 3,
            "Licitação exclusiva para ME, EPP e MEI": 2,
            "Exclusivo para microempresas, empresas de pequeno porte e microempreendedor individual": 2,
            "Credenciamento de pessoa jurídica (MEI) e empresas": 2,
            "Compra não exclusiva para MEI": 2,
            "Aquisição de meias e meio-fio": 0,
            "Material de escritório": 0,
        }
        for texto, nivel in casos.items():
            self.assertEqual(nivel_pelo_texto(texto), nivel, texto)

    def test_itens(self):
        comum = {"description": "Material de limpeza"}
        self.assertEqual(classificar(comum, [item(4), item(5)]), (0, []))
        n, i = classificar(comum, [item(1), item(4), item(3), item(1, situacao=2)])
        self.assertEqual((n, len(i)), (1, 2))
        n, i = classificar(comum, [item(6, "Participação exclusiva para MEI"), item(1)])
        self.assertEqual((n, len(i)), (3, 1))
        n, _ = classificar(comum, [item(1, "Participação exclusiva para ME/EPP")])
        self.assertEqual(n, 1)

    def test_link(self):
        self.assertEqual(link_seguro("javascript:alert(1)"), "")
        self.assertEqual(link_seguro("https://x.gov.br"), "https://x.gov.br")


def edital(n, uf, **x):
    return {"numero_controle_pncp": f"{uf}{n}", "uf": uf, "description": "Limpeza", "situacao_id": "1",
            "modalidade_licitacao_id": "8", "data_fim_vigencia": "2999-01-01T09:00", "orgao_cnpj": uf,
            "data_atualizacao_pncp": "a", "ano": "2027", "numero_sequencial": n,
            "item_url": f"/compras/{uf}/2027/{n}", **x}


class Execucao(unittest.TestCase):
    def rodar(self, pasta, portal):
        """portal: uf -> editais; uf ausente = portal fora do ar para aquela UF."""
        self.itens_lidos = 0

        def falso(url, **_):
            if "/itens" in url:
                self.itens_lidos += 1
                return [item(1)]
            uf = url.split("ufs=")[1][:2]
            if uf not in portal:
                raise ConnectionError("fora do ar")
            return {"items": portal[uf], "total": len(portal[uf])}

        with mock.patch.object(coletor, "baixar", falso), \
                mock.patch.object(sys, "argv", ["x", str(pasta), "--ufs", "SE,AL"]), \
                mock.patch("builtins.print"):
            coletor.main()
        d = json.loads((pasta / "licitacoes.json").read_text("utf-8"))
        return {x["id"] for x in d["licitacoes"]}, d["ufs_com_falha"]

    def test_memoria_e_falhas(self):
        with tempfile.TemporaryDirectory() as t:
            pasta = Path(t)
            se, al = edital(1, "SE"), edital(1, "AL")
            self.assertEqual(self.rodar(pasta, {"SE": [se], "AL": [al]}), ({"SE1", "AL1"}, []))
            # Nada mudou: não relê itens. AL fora do ar: mantém o que já sabia.
            self.assertEqual(self.rodar(pasta, {"SE": [se]}), ({"SE1", "AL1"}, ["AL"]))
            self.assertEqual(self.itens_lidos, 0)
            # AL voltou sem o edital: ele sai. SE foi atualizado: relê.
            novo = edital(1, "SE", data_atualizacao_pncp="b")
            self.assertEqual(self.rodar(pasta, {"SE": [novo], "AL": []}), ({"SE1"}, []))
            self.assertEqual(self.itens_lidos, 1)
            # Portal todo fora do ar: sai com erro e não apaga nada.
            with self.assertRaises(SystemExit):
                self.rodar(pasta, {})
            self.assertIn("SE1", (pasta / "licitacoes.json").read_text("utf-8"))


if __name__ == "__main__":
    unittest.main()
