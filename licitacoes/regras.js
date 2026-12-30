// Regras de seleção e nota das licitações. Usado pela página e pelos testes.
(function (raiz) {
  const RAMOS = {
    "Limpeza e conservação": "limpeza, higiene, saneante, detergente, desinfetante, papel toalha, papel higienico, zeladoria, faxina, copeira",
    "Alimentação e eventos": "alimenticio, alimento, lanche, refeicao, refeicoes, marmita, marmitex, coffee break, buffet, padaria, panificacao, paes, bolo, salgado, carne, hortifruti, agua mineral",
    "Obras, pintura e reparos": "pintura, pedreiro, alvenaria, reforma, manutencao predial, material de construcao, hidraulico, hidraulica, encanador, tinta, serralheria, marcenaria, vidracaria, gesso, telhado",
    "Elétrica e ar-condicionado": "eletrico, eletrica, eletricista, iluminacao, lampada, luminaria, ar condicionado, condicionador de ar, condicionadores de ar, climatizacao, refrigeracao",
    "Informática": "informatica, computador, notebook, impressora, toner, cartucho, monitor, software, rede logica, cabeamento, website, periferico",
    "Gráfica e comunicação visual": "grafica, impresso, impressos, banner, faixa, adesivo, placa, sinalizacao, letreiro, panfleto, folder, carimbo, plotagem, comunicacao visual, impressao",
    "Foto, vídeo e marketing": "fotografia, fotografo, filmagem, video, audiovisual, publicidade, marketing, redes sociais, design, midia",
    "Festas, som e cultura": "sonorizacao, som, palco, evento, eventos, musical, musico, artista, decoracao, brinquedo, tenda, oficina cultural, locutor",
    "Roupas, uniformes e brindes": "uniforme, camiseta, camisa, confeccao, vestuario, costura, bordado, calcado, brinde, trofeu, medalha, tecido, enxoval, cama mesa e banho",
    "Papelaria e escritório": "expediente, escritorio, papelaria, papel a4, caneta, material escolar, livro, didatico",
    "Móveis e utensílios": "movel, moveis, mobiliario, cadeira, armario, colchao, eletrodomestico, utensilio, copa e cozinha",
    "Jardinagem e agro": "jardinagem, jardim, poda, rocada, capina, muda, grama, agricola, racao, sementes, adubo",
    "Transporte e veículos": "transporte, frete, motorista, veiculo, pneu, mecanica, autopecas, lavagem de veiculos, borracharia, van, mudanca",
    "Beleza e cuidados": "cabeleireiro, manicure, barbeiro, estetica, cosmetico, massagem",
    "Cursos e oficinas": "curso, capacitacao, treinamento, instrutor, oficineiro, palestra, aulas, professor",
    "Saúde e higiene pessoal": "medico hospitalar, odontologico, fralda, epi, luva, mascara, curativo, enfermagem, hospitalar",
  };
  const MODALIDADES = { 8: "Dispensa", 12: "Credenciamento", 6: "Pregão eletrônico", 7: "Pregão presencial", 4: "Concorrência eletrônica" };

  const limpar = t => (t || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();
  const termos = t => (t || "").split(/[,;\n]/).map(limpar).filter(Boolean);
  // Palavra inteira, aceitando plural simples: "tinta" acha "tintas", mas "som" não acha "somente".
  const cache = {};
  const acha = (texto, termo) => (cache[termo] ||= new RegExp(`(^| )${termo.replace(/ /g, "s? ")}(s|es)?( |$)`)).test(texto);

  // Prazos do PNCP vêm no horário de Brasília, sem fuso.
  const diasAte = (fim, agora) => (new Date(fim + ":00-03:00") - agora) / 864e5;

  function teto(agora) {
    const ano = +new Date(agora - 3 * 36e5).getUTCFullYear();
    return ano <= 2026 ? 81000 : ano === 2027 ? 110000 : 140000; // LC 238/2026
  }

  function preparar(l) {
    return Object.assign(l, { _o: limpar(l.o), _i: limpar(l.it.join(" ")), _m: limpar(l.mun) });
  }

  // Devolve null se a licitação não serve para o perfil; senão nota de 0 a 100, motivos e alertas.
  function avaliar(l, perfil, agora) {
    const dias = diasAte(l.fim, agora);
    if (dias <= 0) return null;
    if (perfil.nivel && l.n < perfil.nivel) return null;
    const mesmaUf = !!perfil.uf && l.uf === perfil.uf;
    if (perfil.soUf && perfil.uf && !mesmaUf) return null;
    const limite = teto(agora);
    if (l.vi.length && l.vi[0] > limite && !l.sig) return null; // nem o menor item cabe no teto
    if (termos(perfil.excluir).some(t => acha(l._o, t))) return null;

    const lista = [...termos(perfil.palavras), ...(perfil.ramos || []).flatMap(r => termos(RAMOS[r]))];
    let nota = 0;
    const motivos = [], alertas = [];
    if (lista.length) {
      const noObjeto = lista.filter(t => acha(l._o, t));
      const nosItens = lista.filter(t => !noObjeto.includes(t) && acha(l._i, t));
      if (!noObjeto.length && !nosItens.length) return null;
      nota += noObjeto.length ? 25 : 10;
      motivos.push(noObjeto.length ? `É do seu ramo (${noObjeto.slice(0, 2).join(", ")})` : `Tem item do seu ramo (${nosItens.slice(0, 2).join(", ")})`);
    } else nota += 10;

    if (l.n === 3) { nota += 25; motivos.push("Só MEI participa"); }
    else if (l.n === 2) { nota += 15; motivos.push("O edital cita MEI"); }
    else { nota += 10; motivos.push("Reservada a pequenos negócios, incluindo MEI"); }

    if (+l.m === 8) { nota += 15; motivos.push("Dispensa: processo mais simples e rápido"); }
    else if (+l.m === 12) { nota += 13; motivos.push("Credenciamento: aceita vários prestadores"); }
    else if (+l.m === 6) nota += 7;
    else if (+l.m === 7) { nota += mesmaUf ? 5 : 0; alertas.push("Sessão presencial: é preciso ir até a cidade"); }

    if (!l.v) { nota += 4; alertas.push("Valor não informado: confira no edital"); }
    else if (l.v <= limite && !l.sig) { nota += l.v < 1500 ? 6 : 15; motivos.push("O total cabe no teto anual do MEI"); }
    else if (l.v <= limite) { nota += 8; alertas.push("Parte dos itens está sem valor informado"); }
    else { nota += 3; alertas.push("O total passa do teto anual do MEI: escolha só alguns itens e confira se o edital não julga por lote"); }

    const mesmaCidade = !!perfil.cidade && mesmaUf && l._m === limpar(perfil.cidade);
    if (mesmaCidade) { nota += 12; motivos.push("Na sua cidade"); }
    else if (mesmaUf) { nota += 8; motivos.push("No seu estado"); }

    if (dias < 1) { nota += 0; alertas.push("Fecha em menos de 24 horas"); }
    else if (dias < 3) { nota += 3; alertas.push("Prazo curto"); }
    else nota += 8;

    if (l.srp) alertas.push("Registro de preços: ganhar não garante que o órgão vai comprar");
    return { l, nota: Math.min(100, nota), motivos, alertas, dias };
  }

  function escolher(licitacoes, perfil, agora) {
    return licitacoes.map(l => avaliar(l, perfil, agora)).filter(Boolean)
      .sort((a, b) => b.nota - a.nota || a.dias - b.dias);
  }

  raiz.Regras = { RAMOS, MODALIDADES, limpar, preparar, avaliar, escolher, teto, diasAte };
  if (typeof module !== "undefined") module.exports = raiz.Regras;
})(typeof window === "undefined" ? globalThis : window);
