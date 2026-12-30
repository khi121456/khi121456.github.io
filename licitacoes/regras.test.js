const test = require("node:test"), assert = require("node:assert");
const R = require("./regras.js");
const agora = new Date("2027-01-05T12:00:00-03:00");
const lic = x => R.preparar({ id: "1", n: 1, o: "Aquisição de tintas", it: ["Rolo"], mun: "São Paulo", uf: "SP", m: "8", fim: "2027-01-12T09:00", v: 9000, vi: [9000], sig: 0, srp: false, ...x });
const perfil = { uf: "SP", cidade: "sao paulo", ramos: ["Obras, pintura e reparos"] };

test("teto do MEI acompanha o ano de Brasília", () => {
  assert.equal(R.teto(new Date("2026-12-31T23:30:00-03:00")), 81000);
  assert.equal(R.teto(agora), 110000);
  assert.equal(R.teto(new Date("2028-01-01T00:00:00-03:00")), 140000);
});
test("filtra vencida, fora do ramo, excluída e acima do teto", () => {
  assert.ok(R.avaliar(lic(), perfil, agora));
  assert.equal(R.avaliar(lic({ fim: "2027-01-05T11:59" }), perfil, agora), null);
  assert.equal(R.avaliar(lic({ o: "Contratação somente de fretamento" }), { palavras: "som" }, agora), null);
  assert.equal(R.avaliar(lic(), { ...perfil, excluir: "tinta" }, agora), null);
  assert.equal(R.avaliar(lic({ v: 5e5, vi: [500000] }), perfil, agora), null);
  assert.equal(R.avaliar(lic(), { ...perfil, nivel: 3 }, agora), null);
  assert.equal(R.avaliar(lic({ uf: "RJ" }), { ...perfil, soUf: true }, agora), null);
});
test("exclusiva para MEI fica na frente", () => {
  const r = R.escolher([lic(), lic({ id: "2", n: 3 })], perfil, agora);
  assert.deepEqual(r.map(x => x.l.id), ["2", "1"]);
});
