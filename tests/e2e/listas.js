/* As listas que os sites desenham, em vez de usar a do navegador. Cada uma imita, no que importa, um componente muito
   usado: o que o Windows vê, quando ela abre e, principalmente, quando ela joga fora o que foi escrito. */

/** A lista aberta. Quem escolhe é o clique na opção, e só ele. */
function abrir(perto, opcoes, aoClicar) {
  const lista = document.createElement("ul");
  lista.setAttribute("role", "listbox");
  for (const texto of opcoes) {
    const o = document.createElement("li");
    o.setAttribute("role", "option");
    o.tabIndex = -1;
    o.textContent = texto;
    o.onclick = () => aoClicar(texto);
    lista.append(o);
  }
  const c = perto.getBoundingClientRect();
  lista.style.left = `${c.left + scrollX}px`;
  lista.style.top = `${c.bottom + scrollY}px`;
  document.body.append(lista);
  return lista;
}

/** Caixa de escrever que filtra. Ao sair dela, a lista fecha e o texto some: é o que engana quem só digita. */
function comFiltro(campo, caixa, opcoes, mostrar, aoEscolher) {
  const dona = campo.getAttribute("role") ? campo : caixa;
  let lista = null, valor = "";
  const fechar = () => { lista?.remove(); lista = null; dona.setAttribute("aria-expanded", "false"); };
  const escolher = (o) => { valor = o; mostrar(o); aoEscolher(o); fechar(); };
  const abre = () => {
    fechar();
    const filtro = campo.value === valor ? "" : campo.value.toLowerCase();
    dona.setAttribute("aria-expanded", "true");
    lista = abrir(caixa, opcoes.filter((o) => o.toLowerCase().includes(filtro)), escolher);
    lista.onmousedown = (e) => e.preventDefault(); // com o mouse, o cursor não sai da caixa
  };
  caixa.onmousedown = (e) => { if (e.target !== campo) e.preventDefault(); campo.focus(); if (lista) fechar(); else abre(); };
  campo.oninput = abre;
  campo.onkeydown = (e) => { if (e.key === "Escape") fechar(); if (e.key === "ArrowDown" && !lista) abre(); };
  campo.onblur = () => { fechar(); mostrar(valor); };
}

/** O que foi escolhido fica num texto solto, e a caixa de escrever, ao lado dele, tem a largura do cursor. */
function comTextoSolto(raiz, nome, opcoes, aoEscolher) {
  raiz.innerHTML = `<p id="nome-${raiz.id}">${nome}</p><div class="caixa"><span>Selecione...</span>
    <input class="fina" role="combobox" aria-expanded="false" aria-autocomplete="list" aria-labelledby="nome-${raiz.id}"></div>`;
  const campo = raiz.querySelector("input");
  const mostrar = (v) => { campo.value = ""; raiz.querySelector("span").textContent = v || "Selecione..."; };
  comFiltro(campo, raiz.querySelector(".caixa"), opcoes, mostrar, aoEscolher);
}

/** Um botão com o que foi escolhido. O nome dela está só escrito em cima. */
function comBotao(raiz, nome, opcoes, aoEscolher) {
  raiz.innerHTML = `<p>${nome}</p><div class="caixa" role="button" tabindex="0" aria-haspopup="listbox">\u200b</div>`;
  const botao = raiz.querySelector(".caixa");
  let lista = null;
  botao.onmousedown = (e) => {
    e.preventDefault();
    if (lista) { lista.remove(); lista = null; return; }
    lista = abrir(botao, opcoes, (o) => { botao.textContent = o; aoEscolher(o); lista.remove(); lista = null; });
  };
}

document.head.insertAdjacentHTML("beforeend", `<style>
  .caixa { position: relative; border: 1px solid #999; border-radius: 4px; height: 36px; padding: 0 8px; width: 400px; line-height: 36px; }
  .caixa > * { position: absolute; top: 9px; line-height: normal; }
  .caixa .fina { width: 4px; border: 0; outline: 0; padding: 0; margin: 0; font: inherit; }
  .caixa .larga { width: 380px; border: 0; outline: 0; font: inherit; }
  [role=listbox] { position: absolute; background: #fff; border: 1px solid #999; margin: 2px 0 0; padding: 0; width: 416px;
    max-height: 190px; overflow: auto; z-index: 9; list-style: none; }
  [role=option] { padding: 8px; } [role=option]:hover { background: #dde; }
</style>`);
