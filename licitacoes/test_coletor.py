import unittest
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


if __name__ == "__main__":
    unittest.main()
