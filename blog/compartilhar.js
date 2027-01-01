// Botões de compartilhar dos textos e estudos. WhatsApp e X são links comuns e funcionam sem este arquivo;
// ele liga os que dependem do aparelho: enviar o áudio, abrir o "compartilhar" do celular e copiar o link.
(function () {
  var artigo = document.querySelector("article[data-link]");
  if (!artigo) return;
  var d = artigo.dataset, arquivo = null, buscando = false;

  function dizer(botao, texto) {
    botao.querySelector("b").textContent = texto;
  }
  function voltar(botao) {
    setTimeout(function () { dizer(botao, botao.dataset.nome); }, 3500);
  }
  function pelaMensagem() {      // aparelho que não envia arquivo: vai a mensagem com o link, onde o áudio toca
    location.href = d.whatsAudio;
  }

  function enviarAudio(botao) {
    if (buscando) return;
    if (arquivo) return entregar(botao);
    buscando = true;
    dizer(botao, "Preparando o áudio…");
    fetch(d.audio).then(function (r) {
      if (!r.ok) throw new Error(r.status);
      return r.blob();
    }).then(function (b) {
      arquivo = new File([b], d.arquivo, { type: "audio/mpeg" });
      buscando = false;
      entregar(botao);
    }).catch(function () {
      buscando = false;
      dizer(botao, botao.dataset.nome);
      pelaMensagem();
    });
  }
  function entregar(botao) {
    if (!navigator.canShare || !navigator.canShare({ files: [arquivo] })) {
      dizer(botao, botao.dataset.nome);
      return pelaMensagem();
    }
    navigator.share({ files: [arquivo], title: d.titulo }).then(function () {
      dizer(botao, botao.dataset.nome);
    }).catch(function (e) {
      // com internet lenta o celular pede um segundo toque; o áudio já está guardado e abre na hora
      if (e.name === "NotAllowedError") dizer(botao, "Pronto. Toque de novo para enviar");
      else dizer(botao, botao.dataset.nome);
    });
  }

  function copiar(botao) {
    var certo = function () { dizer(botao, "Link copiado"); voltar(botao); };
    var manual = function () { window.prompt("Copie o link:", d.link); };
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(d.link).then(certo, manual);
    else manual();
  }

  function maisOpcoes() {
    navigator.share({ title: d.titulo, text: d.resumo, url: d.link }).catch(function () {});
  }

  var acoes = { audio: enviarAudio, copiar: copiar, mais: maisOpcoes };
  document.querySelectorAll("button[data-acao]").forEach(function (b) {
    if (b.dataset.acao === "mais" && !navigator.share) return;
    b.dataset.nome = b.querySelector("b").textContent;
    b.hidden = false;
    b.addEventListener("click", function () { acoes[b.dataset.acao](b); });
  });
})();
